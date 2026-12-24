"""Build a bounded, archive-only multi-model player catalog from genuine NOAA fields."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from pipelines.rrfs_refs_inventory import BASE, NoRedirect, get, parse_listing
from pipelines.hrrr_subset import source_url
from pipelines.rrfs_refs_map_pilot import map_field

RUN=datetime(2026,12,24,tzinfo=timezone.utc)
LEADS=(3,4,5)
BOUNDS=(-87,28,-78,34.4)
CAP=8*1024*1024
PRODUCTS={
 "HRRR":("temperature","reflectivity"),
 "RRFS":("temperature","reflectivity"),
 "REFS":("refc40","uh75"),
}
LABELS={
 "temperature":("2 m temperature","K","deterministic","°F"),
 "reflectivity":("Simulated composite reflectivity","dBZ","deterministic","dBZ"),
 "refc40":("Neighborhood probability: REFC >40 dBZ","%","neighborhood_probability","%"),
 "uh75":("Neighborhood probability: hourly max 2–5 km UH >75 m²/s²","%","neighborhood_probability","%"),
}

def sha(b):return hashlib.sha256(b).hexdigest()
def utc(t):return t.strftime("%Y-%m-%dT%H:%M:%SZ")

def entry(index,run,lead,product,size=None):
    rows=[]
    for line in index.decode("utf-8").splitlines():
        if not line.strip():continue
        p=line.split(":")
        if len(p)<6 or not re.fullmatch(r"\d+(?:\.\d+)?",p[0]) or not p[1].isdigit() or p[2]!="d="+run.strftime("%Y%m%d%H"):
            raise ValueError("Invalid inventory line or initialization")
        off=int(p[1])
        if (rows and off<rows[-1][0]) or (size is not None and off>=size):
            raise ValueError("Invalid inventory offsets")
        rows.append((off,p,line))
    if not rows or rows[0][0]!=0 or len(rows)>5000:
        raise ValueError("Invalid inventory extent")
    matches=[]
    for off,p,line in rows:
        if p[5]!=f"{lead} hour fcst":continue
        if product=="temperature":
            ok=p[3:5]==["TMP","2 m above ground"]
        elif product=="reflectivity":
            ok=p[3]=="REFC" and p[4] in ("entire atmosphere","entire atmosphere (considered as a single layer)") and not any("prob" in x.lower() for x in p[6:])
        elif product in ("refc40","uh75"):
            var,level,threshold=("REFC","entire atmosphere (considered as a single layer)",40) if product=="refc40" else ("MXUPHL","5000-2000 m above ground",75)
            ok=p[3:5]==[var,level] and f"prob >{threshold}" in p and "Neighborhood Probability" in p
        else:raise ValueError("Unknown field")
        if ok:matches.append((off,line))
    if len(matches)!=1:raise ValueError(f"Expected unique field, got {len(matches)}")
    lo,line=matches[0]
    next_off=next((x[0] for x in rows if x[0]>lo),size)
    if sum(x[0]==lo for x in rows)!=1 or next_off is None or not 0<next_off-lo<=CAP:
        raise ValueError("Unbounded, shared or oversized message")
    return lo,next_off-1,line

def locate(model,run,lead):
    if model=="HRRR":return source_url(run,lead),None
    if model=="RRFS":
        prefix=f"rrfs.{run:%Y%m%d}/{run:%H}/rrfs.t{run:%H}z.2dfld.3km.f{lead:03d}.conus.grib2"
    elif model=="REFS":
        prefix=f"refs.{run:%Y%m%d}/{run:%H}/ensprod/refs.t{run:%H}z.prob.f{lead:02d}.conus.grib2"
    else:raise ValueError("Unsupported model")
    meta,body=get(BASE+"?"+urlencode({"list-type":2,"prefix":prefix,"max-keys":10}),512000)
    if body is None:raise ValueError("Source listing unavailable: "+str(meta))
    rows,trunc=parse_listing(body,prefix)
    pairs={x["key"]:x["bytes"] for x in rows}
    if trunc or not pairs.get(prefix) or not pairs.get(prefix+".idx"):raise ValueError("Exact GRIB/index pair not listed")
    return BASE+prefix,pairs[prefix]

def transfer(url,lo,hi,size):
    request=Request(url,headers={"Range":f"bytes={lo}-{hi}","User-Agent":"StormChaseOS/1 research (github.com/JacZerin24/stormchase-os)"})
    with build_opener(NoRedirect).open(request,timeout=30) as r:
        header=r.headers.get("Content-Range","")
        m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",header)
        if r.status!=206 or not m or tuple(map(int,m.groups()[:2]))!=(lo,hi) or int(m[3])<=hi or (size is not None and int(m[3])!=size):
            raise ValueError("Unexpected range response")
        body=r.read(hi-lo+2)
    if len(body)!=hi-lo+1 or body[:4]!=b"GRIB" or body[-4:]!=b"7777" or int.from_bytes(body[8:16],"big")!=len(body):
        raise ValueError("Invalid single GRIB2 message")
    return body,header

def make_catalog(out):
    out.mkdir(parents=True,exist_ok=False)
    assets=out/"assets";assets.mkdir()
    catalog={"schema":"stormchase-forecast-player/1","mode":"archived_research","generatedAt":utc(datetime.now(timezone.utc)),
      "sector":{"id":"southeast","label":"Southeast / Gulf Coast","bounds":list(BOUNDS),"crs":"EPSG:4326"},
      "series":[],"forecastSkillVerified":False,"neighborhoodRadiusVerified":False,"ensembleCompositionVerifiedForRun":False}
    for model,products in PRODUCTS.items():
        for product in products:
            label,units,stat,display=LABELS[product]
            catalog["series"].append({"model":model,"product":product,"label":label,"units":units,"displayUnits":display,
                "statistic":stat,"runAt":utc(RUN),"sector":"southeast","frames":[]})
        # One index fetch per source file, reused for all selected products.
        for lead in LEADS:
            source_error=None
            try:
                url,size=locate(model,RUN,lead)
                info,idx=get(url+".idx",256000)
                if idx is None:raise ValueError("Index unavailable "+str(info))
            except Exception as e:source_error=type(e).__name__+": "+str(e)[:180]
            for series in [s for s in catalog["series"] if s["model"]==model]:
                product=series["product"]
                tag=f"{model.lower()}_{product}_f{lead:03d}"
                frame={"lead":lead,"validAt":utc(RUN+timedelta(hours=lead)),"status":"unavailable"}
                series["frames"].append(frame)
                try:
                    if source_error:raise ValueError(source_error)
                    lo,hi,line=entry(idx,RUN,lead,product,size)
                    body,header=transfer(url,lo,hi,size)
                    path=assets/(tag+".grib2");path.write_bytes(body)
                    report={"source":url,"sourceBytes":len(body),"sourceSHA256":sha(body),"indexSHA256":sha(idx),
                        "indexRecord":line,"contentRange":header,"runAt":utc(RUN),"validAt":frame["validAt"]}
                    threshold={"refc40":40,"uh75":75}.get(product)
                    map_field(path,tag,threshold,report,assets,bounds=BOUNDS,run=RUN,lead=lead,
                        field_kind="reflectivity" if product=="reflectivity" else "temperature")
                    if report.get("state")!="decoded_mapped_research_only":raise ValueError("Missing map QA")
                    frame.update(status="ready",image="assets/"+tag+"_preview.png",imageSHA256=report["previewSHA256"],
                        layer="assets/"+tag+".png",layerSHA256=report["pngSHA256"],
                        source=url,sourceSHA256=report["sourceSHA256"],sourceBytes=len(body),
                        coverage=report["mappedCoverage"],nativeResolutionKm=float(report["gribMetadata"]["DxInMetres"])/1000,
                        metadata="assets/"+tag+".json")
                    if product=="uh75":frame["intervalStartAt"]=utc(RUN+timedelta(hours=lead-1))
                    (assets/(tag+".json")).write_text(json.dumps(report,indent=2)+"\n")
                except Exception as e:
                    frame.update(error=type(e).__name__+": "+str(e)[:220])
                    print(tag,frame["error"],flush=True)
    (out/"catalog.json").write_text(json.dumps(catalog,indent=2)+"\n")
    print(json.dumps({"schema":catalog["schema"],"series":[{"model":s["model"],"product":s["product"],"ready":[f["lead"] for f in s["frames"] if f["status"]=="ready"],"errors":[f.get("error") for f in s["frames"] if f["status"]!="ready"]} for s in catalog["series"]],
        "sourceBytes":sum(f.get("sourceBytes",0) for s in catalog["series"] for f in s["frames"]),
        "assetBytes":sum(p.stat().st_size for p in assets.iterdir())},indent=2))
    # All six series with three frames are the stated acceptance target.
    return all(all(f["status"]=="ready" for f in s["frames"]) for s in catalog["series"])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    return 0 if make_catalog(p.parse_args().out) else 1
if __name__=="__main__":raise SystemExit(main())
