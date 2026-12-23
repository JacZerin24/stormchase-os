"""Public HTTPS acceptance: published real HRRR images and scientific metadata.

Read-only test. Separately verifies GitHub Pages delivery from the server;
it does not establish model skill, observed weather or warning completeness.
"""
from __future__ import annotations
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.parse import urljoin
from urllib.error import HTTPError, URLError
import argparse
import json
import re
import time

ORIGIN="https://jaczerin24.github.io/stormchase-os/"
PREFIX="live/hrrr/"
MAX_BYTES=2_000_000
UA="StormChaseOS/0.2 public model delivery QA (github.com/JacZerin24/stormchase-os)"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect for public HRRR asset")


def read(path:str)->tuple[bytes,dict]:
    if not re.fullmatch(r"[a-zA-Z0-9_./-]+",path) or ".." in path:
        raise ValueError("Untrusted relative public asset path")
    url=urljoin(ORIGIN,PREFIX+path)
    if not url.startswith(ORIGIN+PREFIX):
        raise ValueError("Source URL escapes audited model path")
    with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":UA,"Accept":"application/json,image/png,image/tiff","Cache-Control":"no-cache"}),timeout=20) as response:
        buf=response.read(MAX_BYTES+1)
        metadata={"url":response.geturl(),"status":response.status,
                  "bytes":len(buf),"contentType":response.headers.get("Content-Type")}
    if metadata["url"] != url:
        raise ValueError("Unexpected asset redirect")
    if metadata["status"]!=200 or len(buf)>MAX_BYTES:
        raise ValueError("Model asset unavailable or over byte cap")
    return buf,metadata


class ProbeFailure(ValueError):
    def __init__(self, kind: str, message: str, evidence: dict | None = None):
        super().__init__(message)
        self.kind = kind
        self.evidence = evidence or {}


def utc_time(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError("Expected UTC timestamp")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def check(now: datetime | None = None)->dict:
    actual = now if now is not None else datetime.now(timezone.utc)
    if actual.tzinfo is None or actual.utcoffset().total_seconds() != 0:
        raise ValueError("UTC clock required")
    latest_raw,latest_response=read("latest.json")
    latest=json.loads(latest_raw)
    if latest.get("schema")!="stormchase-hrrr-pages-catalog/1" or latest.get("forecastSkillVerified") is not False:
        raise ValueError("Public model catalog incorrectly promises validated skill")
    records=latest.get("snapshots",[])
    if not isinstance(records,list) or not 1<=len(records)<=6:
        raise ValueError("Public catalog has no verified model snapshots")
    catalog_updated = utc_time(latest["updatedAt"])
    files=[latest_response]
    seen = set()
    prior = None
    for rec in records:
        ident=rec["id"]
        if not re.fullmatch(r"\d{8}T\d\dZ",ident):
            raise ValueError("Malformed snapshot id")
        valid_at = utc_time(rec["validAt"])
        run_at = utc_time(rec["runAt"])
        if ident != valid_at.strftime("%Y%m%dT%HZ") or valid_at.minute or valid_at.second or ident in seen or (prior is not None and valid_at >= prior) or (valid_at-run_at).total_seconds() != 7200:
            raise ValueError("Public catalog snapshot order, identity or run/valid time invalid")
        seen.add(ident)
        prior = valid_at
        if rec["manifest"]!=f"runs/{ident}/candidate.json":
            raise ValueError("Manifest URL mismatch")
        body,info=read(rec["manifest"])
        files.append(info)
        candidate=json.loads(body)
        if candidate.get("schema")!="stormchase-hrrr-live-candidate/1" or \
           candidate.get("status")!="geographic_QA_passed_forecast_skill_not_verified" or \
           candidate.get("calibratedSevereWeatherProbability") is not False or \
           candidate.get("validAt")!=rec["validAt"] or \
           candidate.get("latestRunAt")!=rec["runAt"]:
            raise ValueError("Published source provenance inconsistent")
        if (candidate.get("model") != "HRRR" or
            candidate.get("forecastType") != "model_prediction_not_observation" or
            candidate.get("field") != "2m_temperature" or
            candidate.get("crs") != "EPSG:4326" or
            candidate.get("bounds") != [-103.0, 33.0, -94.0, 39.4]):
            raise ValueError("Unexpected public model, forecast field or geographic contract")
        observed = utc_time(candidate["sourceIndexObservedAt"])
        generated = utc_time(candidate["generatedAt"])
        if not run_at <= observed <= generated <= catalog_updated:
            raise ValueError("Publication source and generation timestamps out of order")
        if candidate["sourceIndexObservedAt"] != rec["sourceObservedAt"]:
            raise ValueError("Catalog and immutable manifest source observation mismatch")
        images = candidate["images"]
        if not isinstance(images, list) or len(images) != 2:
            raise ValueError("Missing or extra forecast cycles")
        for entry, key, lead in zip(images, ("older", "newer"), (3, 2)):
            if (entry.get("key") != key or entry["file"] != key+".png" or
                entry["cog"] != key+".tif" or entry.get("leadHours") != lead or
                entry.get("validAt") != rec["validAt"] or entry.get("units") != "K" or
                (valid_at-utc_time(entry["runAt"])).total_seconds() != lead*3600 or
                not re.fullmatch(r"[0-9a-f]{64}", entry["sourceSha256"])):
                raise ValueError("Unexpected product path")
            for name,hashname in ((entry["file"],"sha256"),(entry["cog"],"cogSha256")):
                raw,resp=read("runs/"+ident+"/"+name)
                if sha256(raw).hexdigest()!=entry[hashname]:
                    raise ProbeFailure("integrity_mismatch", "Production image/COG SHA mismatch", {"asset": resp})
                files.append(resp)
        diff=candidate["difference"]
        if diff["file"]!="difference.png":
            raise ValueError("Unreviewed difference field")
        raw,resp=read("runs/"+ident+"/difference.png")
        if sha256(raw).hexdigest()!=diff["sha256"]:
            raise ProbeFailure("integrity_mismatch", "Forecast difference content changed", {"asset": resp})
        files.append(resp)
    valid=utc_time(records[0]["validAt"])
    lag=(actual-valid).total_seconds()/3600
    evidence = {
        "checkedAt":actual.isoformat(timespec="seconds").replace("+00:00","Z"),
        "scope":"published model integrity and times; not independent forecast verification",
        "latestValidAt":records[0]["validAt"],"latestRunAt":records[0]["runAt"],
        "catalogUpdatedAt":latest.get("updatedAt"),
        "latestSourceObservedAt":records[0].get("sourceObservedAt"),
        "validHourAge":round(lag,3),"snapshotCount":len(records),
        "files":files, "assetIntegrityVerified": True,
        # Every catalog member above completed source/manifest and asset hash checks.
        "verifiedSnapshotMembershipVersion":1,
        "verifiedSnapshotValidTimes":[r["validAt"] for r in records],
    }
    if lag > 3:
        raise ProbeFailure("stale_forecast", "Newest public forecast exceeds three-hour valid-age limit", evidence)
    if lag < -1:
        raise ProbeFailure("future_invalid", "Newest public forecast exceeds one-hour future-valid limit", evidence)
    return {"result":"public_HTTP200_and_content_hash_verified", **evidence}


def audit(*, attempts: int = 4, allow_propagation_retry: bool = False, check_fn=check, sleep_fn=time.sleep) -> dict:
    """Retry bounded transient delivery errors, never turn staleness into success."""
    history = []
    for attempt in range(1, attempts+1):
        evidence = {}
        try:
            result = check_fn()
            return {**result, "attempts": attempt, "priorFailures": history}
        except ProbeFailure as exc:
            kind, evidence = exc.kind, exc.evidence
            retry = allow_propagation_retry and kind in ("stale_forecast", "integrity_mismatch")
            error = str(exc)
        except HTTPError as exc:
            kind, error = "http_error", f"HTTP {exc.code}"
            evidence = {"httpStatus": exc.code, "url": exc.url}
            retry = exc.code in (404, 408, 429, 500, 502, 503, 504)
        except (URLError, TimeoutError, ConnectionError) as exc:
            kind, error, retry = "network_error", str(exc)[:180], True
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            kind, error, retry = "invalid_catalog_or_asset", f"{type(exc).__name__}: {str(exc)[:180]}", False
        except Exception as exc:
            kind, error, retry = "unexpected_error", f"{type(exc).__name__}: {str(exc)[:180]}", False
        history.append({"attempt": attempt, "failureKind": kind, "error": error,
                        "checkedAt": datetime.now(timezone.utc).isoformat()})
        if not retry or attempt == attempts:
            return {"result":"failed", "checkedAt":datetime.now(timezone.utc).isoformat(),
                    "origin":ORIGIN, **evidence, "failureKind":kind, "error":error,
                    "attempts":attempt, "priorFailures":history}
        sleep_fn(10)
    raise ValueError("attempts must be positive")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--after-publish", action="store_true",
                   help="Allow bounded retry of stale or mismatched assets immediately after deployment")
    args=p.parse_args()
    result=audit(allow_propagation_retry=args.after_publish)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 0 if result["result"]=="public_HTTP200_and_content_hash_verified" else 1

if __name__=="__main__":
    raise SystemExit(main())
