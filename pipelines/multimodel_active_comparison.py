"""Archived same-valid comparison and spatial-gradient QA, not skill verification."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.request import Request, build_opener
from pipelines.rrfs_refs_inventory import BASE, NoRedirect, get
from pipelines.rrfs_refs_map_pilot import RUN, LEAD, SPECS, MAX_MESSAGE, choose, download, map_field
from pipelines.hrrr_subset import source_url, parse_idx, choose as choose_hrrr

# Fixed list before looking at probabilities. Ranking is for display stress
# testing only; never use this conditioned sample to estimate forecast skill.
REGIONS = [
    (-122,35,-113,41.4),(-115,32,-106,38.4),(-113,38,-104,44.4),
    (-105,29,-96,35.4),(-103,33,-94,39.4),(-103,39,-94,45.4),
    (-96,28,-87,34.4),(-94,33,-85,39.4),(-94,39,-85,45.4),
    (-87,28,-78,34.4),(-87,34,-78,40.4),(-84,39,-75,45.4),
    (-79,35,-70,41.4),(-79,40,-70,46.4),
]


def sha(body):
    return hashlib.sha256(body).hexdigest()


def score_regions(la, lo, uh, refc, good):
    import numpy as np
    if not (la.shape==lo.shape==uh.shape==refc.shape==good.shape):
        raise ValueError("Inconsistent probability grid")
    lo=(lo+180)%360-180
    scores=[]
    for bounds in REGIONS:
        w,s,e,n=bounds
        inside=(la>=s)&(la<n)&(lo>=w)&(lo<e)&good
        count=int(inside.sum())
        # Reject edge-of-grid boxes before ranking, using conservative native
        # point count. Actual mapped coverage is separately checked.
        if count<40000:
            continue
        u=uh[inside];r=refc[inside]
        scores.append({"bounds":list(bounds),"nativeCells":count,
            "uhPositiveCells":int((u>0).sum()),"refcPositiveCells":int((r>0).sum()),
            "uhAtLeast10Cells":int((u>=10).sum()),"refcAtLeast10Cells":int((r>=10).sum()),
            "uhMax":float(u.max()),"refcMax":float(r.max())})
    scores.sort(key=lambda s:(s["uhAtLeast10Cells"],s["uhPositiveCells"],s["refcAtLeast10Cells"],s["refcPositiveCells"]),reverse=True)
    if not scores or not scores[0]["uhPositiveCells"] or not scores[0]["refcPositiveCells"]:
        raise ValueError("No suitable nonzero probability test domain in fixed candidates")
    return scores


def native_probabilities(path):
    # Use the already-validated GRIB's native coordinates; selection is only
    # exploratory. Final map_field runs full checks for every displayed field.
    from pipelines.hrrr_georeg import raster_grid  # initialize native libraries in known order
    import eccodes as ec
    import numpy as np
    with path.open("rb") as f:
        gid=ec.codes_grib_new_from_file(f)
        if gid is None:
            raise ValueError("No GRIB")
        try:
            v=np.asarray(ec.codes_get_values(gid),dtype=float)
            la=np.asarray(ec.codes_get_array(gid,"latitudes"),dtype=float)
            lo=np.asarray(ec.codes_get_array(gid,"longitudes"),dtype=float)
            good=np.isfinite(v)&(v>=0)&(v<=100)&np.isfinite(la)&np.isfinite(lo)
            if ec.codes_get_long(gid,"bitmapPresent"):
                good &= np.asarray(ec.codes_get_array(gid,"bitmap"))==1
            return la,lo,v,good
        finally:
            ec.codes_release(gid)


def acquire_hrrr(out):
    url=source_url(RUN,LEAD)
    meta,idx=get(url+".idx",256000)
    if idx is None:
        raise ValueError("HRRR index unavailable "+str(meta))
    rec,hi=choose_hrrr(parse_idx(idx.decode("utf-8"),RUN),"TMP","2 m above ground")
    lo=rec.offset
    if rec.descriptor!="4 hour fcst" or hi is None or not 0<hi-lo+1<=MAX_MESSAGE:
        raise ValueError("HRRR index selection failed")
    req=Request(url,headers={"Range":f"bytes={lo}-{hi}",
        "User-Agent":"StormChaseOS/1 research (github.com/JacZerin24/stormchase-os)"})
    with build_opener(NoRedirect).open(req,timeout=30) as resp:
        header=resp.headers.get("Content-Range","")
        m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",header)
        if resp.status!=206 or not m or tuple(map(int,m.groups()[:2]))!=(lo,hi) or int(m[3])<=hi:
            raise ValueError("HRRR range response mismatch")
        body=resp.read(hi-lo+2)
    if len(body)!=hi-lo+1 or body[:4]!=b"GRIB" or body[-4:]!=b"7777" or int.from_bytes(body[8:16],"big")!=len(body):
        raise ValueError("HRRR message framing mismatch")
    tag="hrrr_tmp2m"
    path=out/(tag+".grib2");path.write_bytes(body)
    return path,{"tag":tag,"source":url,"sourceBytes":len(body),"sourceSHA256":sha(body),
        "indexRecord":rec.raw,"indexSHA256":sha(idx),"contentRange":header,"state":"transport_verified",
        "runAt":"2026-12-24T00:00:00Z","validAt":"2026-12-24T04:00:00Z"}


def paired_delta(rrfs,hrrr):
    import numpy as np
    if rrfs.shape!=hrrr.shape:
        raise ValueError("Unequal output grid")
    both=np.isfinite(rrfs)&np.isfinite(hrrr)
    if both.mean()<.97:
        raise ValueError("Insufficient shared coverage")
    d=np.where(both,rrfs-hrrr,np.nan).astype(np.float32)
    return d,{"pairedCoverage":float(both.mean()),"meanRRFSMinusHRRR_K":float(np.nanmean(d)),
        "meanAbsoluteDifference_K":float(np.nanmean(abs(d))),
        "rmsDifference_K":float(np.sqrt(np.nanmean(d*d))),"minDifference_K":float(np.nanmin(d)),
        "maxDifference_K":float(np.nanmax(d)),"pairedPixels":int(both.sum()),
        "meaning":"forecast disagreement, not error or skill; same initialization and valid time"}


def main():
    from pipelines.hrrr_georeg import write_cog,png_rgba
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    out=p.parse_args().out;out.mkdir(parents=True,exist_ok=False)
    report={"schema":"stormchase-active-comparison/1","researchOnly":True,
        "runAt":"2026-12-24T00:00:00Z","validAt":"2026-12-24T04:00:00Z",
        "products":[],"status":"started","forecastSkillVerified":False,
        "neighborhoodRadiusVerified":False,"compositionVerifiedForRun":False}
    try:
        paths={}; thresholds={}; records={}
        for tag,key,size,model,rec,threshold in SPECS:
            result={"tag":tag,"source":BASE+key,"state":"started","runAt":report["runAt"],"validAt":report["validAt"]}
            report["products"].append(result);records[tag]=result
            meta,idx=get(BASE+key+".idx",256000)
            if idx is None:
                raise ValueError("RRFS/REFS index unavailable "+str(meta))
            entry=choose(idx,size,model,rec,threshold)
            body,header=download(key,size,entry)
            result.update(state="transport_verified",sourceBytes=len(body),sourceSHA256=sha(body),
                indexSHA256=sha(idx),indexRecord=entry["raw"],contentRange=header)
            path=out/(tag+".grib2");path.write_bytes(body);paths[tag]=path;thresholds[tag]=threshold
        path,h=acquire_hrrr(out);report["products"].append(h);records[h["tag"]]=h;paths[h["tag"]]=path;thresholds[h["tag"]]=None
        la,lo,u,good=native_probabilities(paths["refs_uh75"])
        la2,lo2,r,good2=native_probabilities(paths["refs_refc40"])
        if not np.array_equal(la,la2) or not np.array_equal(lo,lo2):
            raise ValueError("REFS native coordinates differ")
        scores=score_regions(la,lo,u,r,good&good2)
        report["regionRanking"]=scores
        report["selectionNote"]="Conditioned on nonzero forecast probabilities only to stress test visualization; not a verification sample."
        bounds=tuple(scores[0]["bounds"]);report["bounds"]=list(bounds)
        arrays={}
        for tag in paths:
            arrays[tag]=map_field(paths[tag],tag,thresholds[tag],records[tag],out,bounds=bounds)
        if not all(np.nanmax(arrays[t])>0 for t in ("refs_uh75","refs_refc40")):
            raise ValueError("Nonzero native signals disappeared from sampled map")
        d,stats=paired_delta(arrays["rrfs_tmp2m"],arrays["hrrr_tmp2m"])
        report["comparison"]=stats
        report["differenceCOGSHA256"]=write_cog(out/"rrfs_minus_hrrr.tif",d,bounds)
        Image.fromarray(png_rgba(d,"trend"),"RGBA").save(out/"rrfs_minus_hrrr.png")
        report["differencePNGSHA256"]=sha((out/"rrfs_minus_hrrr.png").read_bytes())
        # Overview for human inspection, not a geographic overlay.
        canvas=Image.new("RGB",(1120,950),(20,28,42));draw=ImageDraw.Draw(canvas)
        font=ImageFont.truetype("DejaVuSans.ttf",19)
        draw.text((30,20),"HRRR / RRFS / REFS | archived 00Z 24 Dec 2026 F004, valid 04Z",font=font,fill="white")
        names=[("hrrr_tmp2m","HRRR 2m temperature"),("rrfs_tmp2m","RRFS 2m temperature"),
               ("refs_refc40","REFS REFC >40 dBZ"),("refs_uh75","REFS 2–5 km UH >75")]
        for i,(tag,title) in enumerate(names):
            im=Image.open(out/(tag+"_preview.png")).convert("RGB");im.thumbnail((550,430))
            canvas.paste(im,(10+(i%2)*555,65+(i//2)*440))
        canvas.save(out/"multimodel_overview.png")
        report["overviewSHA256"]=sha((out/"multimodel_overview.png").read_bytes())
        report["status"]="mapped_research_only"
    except Exception as exc:
        report["error"]=type(exc).__name__+": "+str(exc)[:400]
    (out/"active_comparison_manifest.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if report["status"]=="mapped_research_only" else 1

if __name__=="__main__":
    raise SystemExit(main())
