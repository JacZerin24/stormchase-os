"""Fixed-date, research-only RRFS/REFS GRIB map pilot. Never deploys."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener

from pipelines.rrfs_refs_inventory import BASE, NoRedirect, get, inspect_index

RUN = datetime(2026, 12, 24, tzinfo=timezone.utc)
LEAD = 4
RRFS = "rrfs.20261224/00/rrfs.t00z.2dfld.3km.f004.conus.grib2"
REFS = "refs.20261224/00/ensprod/refs.t00z.prob.f04.conus.grib2"
# Observed object size and exact record IDs from 51538080400.
SPECS = [
    ("rrfs_tmp2m", RRFS, 351923985, "rrfs", "74", None),
    ("refs_refc40", REFS, 59985927, "refs", "4", 40),
    ("refs_uh75", REFS, 59985927, "refs", "12", 75),
]
MAX_MESSAGE = 8*1024*1024


def choose(index_body, size, model, record, threshold):
    entries = inspect_index(index_body, RUN, LEAD, size, model)["candidateFields"]
    candidates = [e for e in entries if e["recordId"] == record]
    if len(candidates) != 1:
        raise ValueError("Previously observed index record missing or ambiguous")
    e = candidates[0]
    p = e["raw"].split(":")
    if threshold is not None:
        expected = ("REFC" if threshold == 40 else "MXUPHL")
        level = ("entire atmosphere (considered as a single layer)" if threshold == 40
                 else "5000-2000 m above ground")
        if p[3:6] != [expected, level, "4 hour fcst"] or f"prob >{threshold}" not in p or "Neighborhood Probability" not in p:
            raise ValueError("Probability inventory semantics changed")
    if e["sharedMessage"] or not 0 < e["byteEndInclusive"]-e["byteStart"]+1 <= MAX_MESSAGE:
        raise ValueError("Shared or oversized GRIB message")
    return e


def download(key, size, entry):
    lo, hi = entry["byteStart"], entry["byteEndInclusive"]
    request = Request(BASE+key, headers={"Range": f"bytes={lo}-{hi}",
        "User-Agent": "StormChaseOS/1 research (github.com/JacZerin24/stormchase-os)"})
    with build_opener(NoRedirect).open(request, timeout=30) as response:
        expected = f"bytes {lo}-{hi}/{size}"
        if response.status != 206 or response.headers.get("Content-Range") != expected:
            raise ValueError("Unexpected HTTP Range response")
        body = response.read(hi-lo+2)
    if len(body) != hi-lo+1 or body[:4] != b"GRIB" or body[-4:] != b"7777" or int.from_bytes(body[8:16],"big") != len(body):
        raise ValueError("Invalid or incomplete single GRIB2 framing")
    return body, expected


def map_field(path, tag, threshold, report, out, bounds=None, run=RUN, lead=LEAD, field_kind='temperature'):
    # Import GDAL/rasterio before ecCodes, consistent with existing pipeline.
    from pipelines.hrrr_georeg import BOUNDS, STEP_DEG, raster_grid, unit_sphere, write_cog, png_rgba
    BOUNDS = BOUNDS if bounds is None else bounds
    valid_time = run + timedelta(hours=lead)
    if field_kind not in ("temperature", "reflectivity"):
        raise ValueError("Unsupported deterministic field")
    import numpy as np
    import eccodes as ec
    from scipy.spatial import cKDTree
    from PIL import Image, ImageDraw, ImageFont

    def key(gid, name):
        try:
            return None if ec.codes_is_missing(gid, name) else ec.codes_get(gid, name)
        except ec.CodesInternalError:
            return None

    with path.open("rb") as fd:
        gid = ec.codes_grib_new_from_file(fd)
        if gid is None:
            raise ValueError("No decoded message")
        try:
            names = ("edition","centre","discipline","parameterCategory","parameterNumber","shortName",
                "name","units","typeOfLevel","level","gridType","numberOfPoints","bitmapPresent",
                "numberOfMissing","dataDate","dataTime","validityDate","validityTime","startStep",
                "endStep","stepType","stepRange","productDefinitionTemplateNumber","probabilityType",
                "scaleFactorOfUpperLimit","scaledValueOfUpperLimit","scaleFactorOfLowerLimit",
                "scaledValueOfLowerLimit","typeOfFirstFixedSurface","typeOfSecondFixedSurface",
                "scaledValueOfFirstFixedSurface","scaledValueOfSecondFixedSurface",
                "scaleFactorOfFirstFixedSurface","scaleFactorOfSecondFixedSurface",
                "totalNumberOfForecastProbabilities","typeOfGeneratingProcess","missingValue",
                "Nx","Ny","DxInMetres","DyInMetres")
            m = {k:key(gid,k) for k in names}
            # ecCodes may return a display alias (e.g. "sfc") instead of
            # the underlying GRIB code-table integer. Explicitly request the
            # numeric encoding; never whitelist the display alias.
            for surface in ("First", "Second"):
                k = "typeOf"+surface+"FixedSurface"
                m[k+"Code"] = int(ec.codes_get_long(gid, k))
            report["gribMetadata"] = m
            if (m["edition"],m["centre"],m["dataDate"],m["dataTime"],m["validityDate"],m["validityTime"],m["endStep"]) != (2,"kwbc",int(run.strftime("%Y%m%d")),int(run.strftime("%H%M")),int(valid_time.strftime("%Y%m%d")),int(valid_time.strftime("%H%M")),lead):
                raise ValueError("GRIB origin, run or valid-time mismatch")
            ident = (m["discipline"],m["parameterCategory"],m["parameterNumber"])
            if threshold is None and field_kind == "reflectivity":
                if ident not in ((0,16,5),(0,16,196)) or m["typeOfFirstFixedSurfaceCode"] not in (10,200) or m["stepType"] != "instant" or m["startStep"] != lead or m["units"] not in ("dB","dBZ","unknown"):
                    raise ValueError("Wrong deterministic composite reflectivity identity")
                low,high=-40,95
            elif threshold is None:
                if ident != (0,0,0) or (m["typeOfLevel"],m["level"],m["units"]) != ("heightAboveGround",2,"K") or m["stepType"] != "instant":
                    raise ValueError("Wrong temperature identity")
                low, high = 150,350
            else:
                # NCEP tables 4.2-0-16 and 4.2-0-7; probability type 1
                # is > upper limit and type 3 is > lower limit (table 4.9).
                allowed = ((0,16,5),(0,16,196)) if threshold == 40 else ((0,7,199),)
                if ident not in allowed or m["productDefinitionTemplateNumber"] not in (5,9) or m["probabilityType"] not in (1,3):
                    raise ValueError("Probability parameter or template mismatch")
                side = "Upper" if m["probabilityType"] == 1 else "Lower"
                sf, sv = m["scaleFactorOf"+side+"Limit"],m["scaledValueOf"+side+"Limit"]
                if sf is None or sv is None or not abs(sv*10.0**(-sf)-threshold)<1e-6:
                    raise ValueError("GRIB exceedance threshold mismatch")
                if m["stepType"] != "instant" or m["startStep"] != lead or m["productDefinitionTemplateNumber"] != 5:
                    raise ValueError("Expected observed instantaneous probability product template")
                if threshold == 40 and m["typeOfFirstFixedSurfaceCode"] not in (10,200):
                    raise ValueError("Composite reflectivity vertical semantics mismatch")
                if threshold == 75:
                    surfaces=[]
                    for s in ("First","Second"):
                        scale=m["scaleFactorOf"+s+"FixedSurface"]
                        val=m["scaledValueOf"+s+"FixedSurface"]
                        if m["typeOf"+s+"FixedSurfaceCode"] != 103 or scale is None or val is None:
                            raise ValueError("UH vertical layer unresolved")
                        surfaces.append(val*10.0**(-scale))
                    if sorted(surfaces)!=[2000,5000]:
                        raise ValueError("UH layer not 2–5 km AGL")
                low,high=0,100
            vals=np.asarray(ec.codes_get_values(gid),dtype=float)
            la=np.asarray(ec.codes_get_array(gid,"latitudes"),dtype=float)
            lo=np.asarray(ec.codes_get_array(gid,"longitudes"),dtype=float)
            if not len(vals)==len(la)==len(lo)==m["numberOfPoints"]:
                raise ValueError("Grid coordinate/value length mismatch")
            if not np.isfinite(la).all() or not np.isfinite(lo).all():
                raise ValueError("Invalid native coordinates")
            good=np.isfinite(vals)&(np.abs(vals)<1e20)
            if m["bitmapPresent"]:
                bitmap=np.asarray(ec.codes_get_array(gid,"bitmap"),dtype=int)
                if len(bitmap)!=len(vals) or int((bitmap==0).sum())!=m["numberOfMissing"]:
                    raise ValueError("Bitmap/count mismatch")
                good &= bitmap==1
            elif m["numberOfMissing"] != 0:
                raise ValueError("Missing cells without validated bitmap")
            if not good.any() or ((vals[good]<low)|(vals[good]>high)).any():
                raise ValueError("Field values outside physical bounds")
            report.update(nativeValidCells=int(good.sum()),nativeMin=float(vals[good].min()),nativeMax=float(vals[good].max()))
            # Build tree using ALL native points (including missing values).
            # The nearest missing pixel stays missing, never backfilled.
            lo=(lo+180)%360-180
            w,s,e,n=BOUNDS
            nearby=(la>=s-.25)&(la<=n+.25)&(lo>=w-.25)&(lo<=e+.25)
            if nearby.sum()<300:
                raise ValueError("Insufficient native domain coverage")
            glon,glat=raster_grid(BOUNDS,STEP_DEG)
            dist,idx=cKDTree(unit_sphere(lo[nearby],la[nearby])).query(unit_sphere(glon.ravel(),glat.ravel()),k=1)
            km=2*6371.0088*np.arcsin(np.clip(dist/2,0,1))
            native=np.flatnonzero(nearby)[idx]
            present=(km<=5)&good[native]
            if (km<=5).mean()<.97:
                raise ValueError("Geographic coverage below 97%")
            a=np.where(present,vals[native],np.nan).reshape(glat.shape).astype(np.float32)
            if not np.isfinite(a).any():
                raise ValueError("No displayable pixels")
            residuals=[]
            for r in (15,53,80,140):
                for c in (15,75,112,205):
                    p=ec.codes_grib_find_nearest(gid,float(glat[r,c]),float(glon[r,c])%360,npoints=1)[0]
                    if not np.isfinite(a[r,c]):
                        continue
                    residuals.append(abs(float(a[r,c])-float(p.value)))
                    if float(p.distance)>5:
                        raise ValueError("Reference nearest point beyond limit")
            if len(residuals)<8 or max(residuals)>1e-3:
                raise ValueError("Independent lookup path disagrees")
            report.update(mappedCoverage=float(present.mean()),maxNearestKm=float(km.max()),
                          referencePointCount=len(residuals),maxReferenceResidual=max(residuals),
                          mappedMin=float(np.nanmin(a)),mappedMax=float(np.nanmax(a)))
        finally:
            ec.codes_release(gid)
    # Data-layer PNG + a standalone labeled image. Underlying REFS parameter
    # units are threshold units; probability data values use percent.
    if threshold is None and field_kind == "reflectivity":
        from pipelines.hrrr_convective_render import COLOR,paint
        rgba=paint(a,"refc")
        cuts,palette,_=COLOR["refc"]
        ticks=[str(x) for x in cuts]
        title=("HRRR" if tag.startswith("hrrr") else "RRFS")+" | Simulated composite reflectivity (dBZ)"
    elif threshold is None:
        rgba=png_rgba(a,"temperature")
        title=("HRRR" if tag.startswith("hrrr") else "RRFS")+" | 2 m temperature (F)"
        ticks=["0","20","32","40","50","60","70","80","90","100","110"]
        from pipelines.hrrr_georeg import BREAKS_F,COLORS
        palette=COLORS
    else:
        stops=np.array([0,10,20,40,60,80,100])
        palette=np.array([[23,31,48],[42,77,120],[35,137,179],[54,180,151],[226,215,78],[242,133,59],[189,50,90]])
        rgb=np.stack([np.interp(np.nan_to_num(a).ravel(),stops,palette[:,k]) for k in range(3)],axis=1).reshape((*a.shape,3)).astype(np.uint8)
        rgba=np.dstack([rgb,np.where(np.isfinite(a),255,0).astype(np.uint8)])
        title=("REFS | Neighborhood probability REFC > 40 dBZ" if threshold==40 else
               "REFS | Neighborhood probability 2–5 km UH > 75 m2/s2")
        ticks=[str(x)+"%" for x in stops]
    png=out/(tag+".png")
    Image.fromarray(rgba,"RGBA").save(png)
    cog=out/(tag+".tif")
    report["cogSHA256"]=write_cog(cog,a,BOUNDS)
    report["pngSHA256"]=hashlib.sha256(png.read_bytes()).hexdigest()
    canvas=Image.new("RGB",(1000,850),(20,28,42))
    draw=ImageDraw.Draw(canvas)
    try:
        big=ImageFont.truetype("DejaVuSans.ttf",25)
        normal=ImageFont.truetype("DejaVuSans.ttf",17)
    except OSError:
        big=normal=ImageFont.load_default()
    draw.text((40,24),title,fill="white",font=big)
    draw.text((40,60),f"{run:%HZ %b %d %Y} | F{lead:03d} | valid {valid_time:%d %b %HZ} UTC | NOAA NODD",fill="white",font=normal)
    # Scale width to approximate local geographic aspect ratio.
    # Fit to a 600px-high viewport; preserve approximate lon*cos(lat)/lat.
    panel=Image.fromarray(rgba,"RGBA").resize((675,600),Image.Resampling.NEAREST)
    canvas.paste(panel,(145,100),panel)
    w,s,e,n=BOUNDS
    for lat in range(int(np.ceil(s)),int(np.floor(n))+1):
        y=100+600*(n-lat)/(n-s)
        draw.line((139,y,145,y),fill="white")
        draw.text((83,y-8),f"{lat}N",fill="white",font=normal)
    for lon in range(int(np.ceil(w)),int(np.floor(e))+1):
        x=145+675*(lon-w)/(e-w)
        draw.line((x,700,x,706),fill="white")
        draw.text((x-20,710),f"{-lon}W",fill="white",font=normal)
    for j,(color,label) in enumerate(zip(palette,ticks)):
        x=40+j*int(920/len(ticks))
        draw.rectangle((x,753,x+int(920/len(ticks))-3,773),fill=tuple(map(int,color)))
        draw.text((x,777),label,fill="white",font=normal)
    draw.text((40,812),"ARCHIVED RESEARCH | Native nearest-point sampling | Not a warning or tornado probability",fill="white",font=normal)
    canvas.save(out/(tag+"_preview.png"))
    report["previewSHA256"]=hashlib.sha256((out/(tag+"_preview.png")).read_bytes()).hexdigest()
    report["state"]="decoded_mapped_research_only"
    report["bounds"]=list(BOUNDS)
    return a


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    out=p.parse_args().out
    out.mkdir(parents=True,exist_ok=False)
    reports=[]
    for tag,key,size,model,rec,threshold in SPECS:
        result={"tag":tag,"source":BASE+key,"expectedSize":size,"state":"started",
                "runAt":"2026-12-24T00:00:00Z","validAt":"2026-12-24T04:00:00Z"}
        reports.append(result)
        try:
            meta,index=get(BASE+key+".idx",256000)
            if index is None:
                raise ValueError("Index unavailable: "+str(meta))
            entry=choose(index,size,model,rec,threshold)
            body,range_header=download(key,size,entry)
            result.update(indexRecord=entry["raw"],indexSHA256=meta["sha256"],
                          sourceBytes=len(body),sourceSHA256=hashlib.sha256(body).hexdigest(),
                          contentRange=range_header,state="transport_verified")
            path=out/(tag+".grib2")
            path.write_bytes(body)
            map_field(path,tag,threshold,result,out)
        except Exception as exc:
            result["error"]=type(exc).__name__+": "+str(exc)[:300]
    manifest={"schema":"stormchase-multimodel-map-pilot/1","products":reports,
              "bounds":[-103,33,-94,39.4],"crs":"EPSG:4326","researchOnly":True,
              "independentForecastSkillVerified":False,
              "neighborhoodRadiusVerified":False,"ensembleCompositionVerified":False}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps(manifest,indent=2))
    return 0 if all(x["state"]=="decoded_mapped_research_only" for x in reports) else 1


if __name__=="__main__":
    raise SystemExit(main())
