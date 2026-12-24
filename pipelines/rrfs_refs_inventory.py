"""One-shot, read-only operational RRFS/REFS S3 inventory study.

No GRIB transfer, forecast publication, scheduler changes, or skill claims.
Actual object keys must be observed in a bounded listing before index fetch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "https://noaa-rrfs-ops-pds.s3.amazonaws.com/"
MAX_LIST = 512_000
MAX_IDX = 256_000
MAX_KEYS = 500
NS = {"s": "http://s3.amazonaws.com/doc/2006-03-01/"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def iso(t):
    if t.tzinfo is None or t.utcoffset() != timedelta(0):
        raise ValueError("UTC required")
    return t.isoformat(timespec="seconds").replace("+00:00", "Z")


def get(url, limit):
    try:
        req = Request(url, headers={"User-Agent": "StormChaseOS source survey/1 (github.com/JacZerin24/stormchase-os)"})
        with build_opener(NoRedirect).open(req, timeout=15) as response:
            body = response.read(limit + 1)
            if response.status != 200 or len(body) > limit:
                return {"state": "invalid_response", "httpStatus": response.status}, None
            return {"state": "received", "httpStatus": 200, "bytes": len(body),
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "lastModified": response.headers.get("Last-Modified")}, body
    except HTTPError as exc:
        return {"state": "not_found" if exc.code == 404 else "source_error",
                "httpStatus": exc.code}, None
    except (URLError, TimeoutError, OSError) as exc:
        return {"state": "source_error", "httpStatus": None, "errorType": type(exc).__name__}, None


def parse_listing(body, prefix):
    root = ET.fromstring(body)
    if root.tag != "{"+NS["s"]+"}ListBucketResult":
        raise ValueError("not an S3 listing")
    if root.findtext("s:Prefix", namespaces=NS) != prefix:
        raise ValueError("listing prefix mismatch")
    truncated = root.findtext("s:IsTruncated", namespaces=NS)
    if truncated not in ("true", "false"):
        raise ValueError("missing truncation flag")
    rows = []
    for item in root.findall("s:Contents", NS):
        key = item.findtext("s:Key", namespaces=NS)
        size = item.findtext("s:Size", namespaces=NS)
        if not key or not key.startswith(prefix) or not size or not size.isdigit():
            raise ValueError("invalid object metadata")
        rows.append({"key": key, "bytes": int(size),
                     "lastModified": item.findtext("s:LastModified", namespaces=NS)})
    if len(rows) > MAX_KEYS or len({r["key"] for r in rows}) != len(rows):
        raise ValueError("oversized or duplicated listing")
    return rows, truncated == "true"


def select(rows, model, run):
    """Select a listed exact .idx/GRIB pair; never construct an unobserved key."""
    stamp = run.strftime("%H")
    pattern = (rf"rrfs\.t{stamp}z\.2dfld\.3km\.f(\d{{3}})\.conus\.grib2\.idx"
               if model == "rrfs" else
               rf"refs\.t{stamp}z\.prob\.f(\d{{2,3}})\.conus\.grib2\.idx")
    by_key = {x["key"]: x for x in rows}
    candidates = []
    for row in rows:
        m = re.fullmatch(pattern, row["key"].rsplit("/", 1)[-1])
        if not m:
            continue
        lead = int(m[1])
        grib = by_key.get(row["key"][:-4])
        if grib and 1 <= lead <= 18 and 0 < row["bytes"] <= MAX_IDX and grib["bytes"] > 0:
            candidates.append((abs(lead - 4), lead, row["key"], row, grib))
    if not candidates:
        return None
    _, lead, _, idx, grib = min(candidates)
    return lead, idx, grib


def inspect_index(body, run, lead, grib_size, model):
    lines = body.decode("utf-8").splitlines()
    if not lines or len(lines) > 5000:
        raise ValueError("empty or oversized inventory")
    records = []
    previous = -1
    for line in lines:
        if not line.strip():
            continue
        parts = line.split(":")
        if (len(parts) < 6 or not re.fullmatch(r"\d+(?:\.\d+)?", parts[0])
                or not parts[1].isdigit() or parts[2] != "d="+run.strftime("%Y%m%d%H")):
            raise ValueError("unrecognized index syntax or cycle")
        offset = int(parts[1])
        if not previous <= offset < grib_size:
            raise ValueError("invalid offsets")
        previous = offset
        records.append((offset, parts, line))
    if not records or records[0][0] != 0:
        raise ValueError("missing initial offset")
    selected = []
    for offset, p, line in records:
        if model == "rrfs":
            match = p[3:6] == ["TMP", "2 m above ground", f"{lead} hour fcst"]
        else:
            # Inventory discovery only: retain raw descriptors, not inferred
            # thresholds, units, member counts, or neighborhood definitions.
            match = p[3] in ("REFC", "MXUPHL") and re.search(
                r"(?<!\d)"+str(lead)+r" hour (?:fcst|acc|max)", line) is not None
        if match:
            end = next((r[0] for r in records if r[0] > offset), grib_size)-1
            selected.append({"recordId": p[0], "raw": line[:500], "byteStart": offset,
                             "byteEndInclusive": end, "sharedMessage": sum(r[0] == offset for r in records)>1})
    return {"inventoryRecords": len(records), "candidateFields": selected[:20],
            "candidateCount": len(selected)}


def probe(model, run, getter=get):
    if model not in ("rrfs", "refs") or run.minute or run.second or run.microsecond:
        raise ValueError("unsupported model or non-hourly cycle")
    iso(run)
    prefix = f"{model}.{run:%Y%m%d}/{run:%H}/"
    listing_url = BASE+"?"+urlencode({"list-type": 2, "prefix": prefix, "max-keys": MAX_KEYS})
    report = {"model": model.upper(), "runAt": iso(run), "prefix": prefix, "listingUrl": listing_url}
    meta, body = getter(listing_url, MAX_LIST)
    report["listing"] = meta
    if body is None:
        return {**report, "state": "listing_unavailable"}
    try:
        rows, truncated = parse_listing(body, prefix)
        report.update(listedCount=len(rows), listingTruncated=truncated,
                      keySample=[r["key"] for r in rows[:10]])
        pair = select(rows, model, run)
        if not pair and truncated:
            # First live survey showed thousands of soundings before RRFS
            # grids, and REFS products under ensprod/. Narrow once, do not
            # paginate an entire cycle or treat a truncated list as absence.
            family = (f"rrfs.t{run:%H}z.2dfld.3km.f" if model == "rrfs"
                      else f"ensprod/refs.t{run:%H}z.prob.f")
            focused = prefix + family
            url = BASE+"?"+urlencode({"list-type": 2, "prefix": focused, "max-keys": MAX_KEYS})
            meta, body = getter(url, MAX_LIST)
            report.update(focusedPrefix=focused, focusedListingUrl=url, focusedListing=meta)
            if body is None:
                return {**report, "state": "listing_unavailable"}
            rows, truncated = parse_listing(body, focused)
            report.update(focusedCount=len(rows), focusedTruncated=truncated,
                          focusedKeySample=[r["key"] for r in rows[:10]])
            pair = select(rows, model, run)
        if not pair:
            return {**report, "state": "no_pair_in_sample"}
        lead, idx, grib = pair
        index_url = BASE+quote(idx["key"], safe="/")
        meta, body = getter(index_url, MAX_IDX)
        report.update(leadHours=lead, validAt=iso(run+timedelta(hours=lead)),
                      index=idx, grib=grib, indexUrl=index_url, indexResponse=meta)
        if body is None:
            return {**report, "state": "index_unavailable"}
        if len(body) != idx["bytes"]:
            raise ValueError("index size differs from listing")
        result = inspect_index(body, run, lead, grib["bytes"], model)
        return {**report, **result, "state": "index_observed_only"}
    except (ValueError, UnicodeError, ET.ParseError) as exc:
        return {**report, "state": "invalid_metadata", "error": str(exc)[:180]}


def survey(now, getter=get):
    iso(now)
    # Choose a completed synoptic cycle with >=6h allowance, plus one
    # non-synoptic three-hour cycle. No repeated polling or fallback loops.
    anchor = (now-timedelta(hours=6)).replace(minute=0, second=0, microsecond=0)
    synoptic = anchor.replace(hour=anchor.hour//6*6)
    attempts = [probe(m, t, getter) for m in ("rrfs", "refs")
                for t in (synoptic, synoptic-timedelta(hours=3))]
    return {"schema": "stormchase-rrfs-refs-source-survey/1", "checkedAt": iso(now),
            "attempts": attempts, "gribTransferred": False, "gribDecoded": False,
            "publicationEnabled": False, "sourceFirstPublicationAt": None,
            "note": "Bounded listing sample; missing pair is not proof of upstream outage. Index observations do not verify values."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    report = survey(datetime.now(timezone.utc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report, indent=2))
    # Report all outcomes, but make missing dual-model evidence visible in CI.
    models = {x["model"] for x in report["attempts"]
              if x["state"] == "index_observed_only" and x.get("candidateCount", 0)>0}
    return 0 if models == {"RRFS", "REFS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
