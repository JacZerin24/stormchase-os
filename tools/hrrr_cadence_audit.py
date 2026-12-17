"""Read-only, explicit-denominator GitHub publisher cadence audit.
Workflow success is not independent proof of public availability or source readiness.
Provide complete paginated run history for the declared interval.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import json

HOUR=timedelta(hours=1)
OFFSET=timedelta(minutes=48)
EVENTS={"schedule","workflow_dispatch","push"}

def utc(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.utcoffset()!=timedelta(0):
        raise ValueError("UTC timestamps required")
    return dt

def floor_slot(dt):
    shifted=dt-OFFSET
    return shifted.replace(minute=0,second=0,microsecond=0)+OFFSET

def stamp(dt):
    return dt.isoformat(timespec="seconds").replace("+00:00","Z")

def checked_pages(raw):
    """Reject incomplete API pagination, not merely duplicate selected rows.

    Counts describe the supplied query only; the operator must capture the
    publisher workflow, main, all events/statuses, and the full audit interval.
    """
    pages = raw if isinstance(raw, list) else [raw]
    if not pages:
        raise ValueError("At least one GitHub workflow-runs page is required")
    expected = None
    rows = []
    seen = set()
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("workflow_runs"), list):
            raise ValueError("Malformed GitHub workflow-runs page")
        total = page.get("total_count")
        if type(total) is not int or not 0 <= total < 1000:
            raise ValueError("Invalid count or GitHub search cap reached; split the capture")
        if expected is None:
            expected = total
        if total != expected:
            raise ValueError("GitHub page counts changed; capture a stable closed interval")
        for row in page["workflow_runs"]:
            if not isinstance(row, dict) or type(row.get("id")) is not int or row["id"] <= 0:
                raise ValueError("GitHub workflow run must have a positive integer ID")
            if row["id"] in seen:
                raise ValueError("Duplicate run ID across captured rows")
            seen.add(row["id"])
            rows.append(row)
    if len(rows) != expected:
        raise ValueError(f"Incomplete capture: received {len(rows)} of {expected} GitHub runs")
    return rows


def audit(runs, start, end):
    if end<=start or end-start>timedelta(days=31):
        raise ValueError("Use a positive interval no longer than 31 days")
    first=floor_slot(start)
    if first<start:
        first+=HOUR
    stop=floor_slot(end)
    selected={}
    for r in runs:
        if r.get("head_branch")!="main" or r.get("event") not in EVENTS:
            continue
        if "id" not in r:
            raise ValueError("Run ID required")
        created=utc(r["created_at"])
        if r["id"] in selected:
            raise ValueError("Duplicate run ID; deduplicate pages before audit")
        selected[r["id"]]=(r,created)
    slots=[]
    for i in range(max(0,int((stop-first)/HOUR))):
        s=first+i*HOUR
        e=s+HOUR
        rr=[(r,c) for r,c in selected.values() if s<=c<e]
        successes=[r for r,c in rr if r.get("status")=="completed" and r.get("conclusion")=="success" and c<=utc(r["updated_at"])<e]
        slots.append({"slotStart":stamp(s),"slotEnd":stamp(e),"runIds":[r["id"] for r,c in rr],
                      "sameWindowSuccessIds":[r["id"] for r in successes],
                      "state":"success" if successes else ("started_without_same_window_success" if rr else "no_run_created")})
    total=len(slots)
    started=sum(bool(s["runIds"]) for s in slots)
    success=sum(s["state"]=="success" for s in slots)
    return {"scope":"main publisher workflow completion; not public uptime or source availability",
            "intervalStart":stamp(start),"intervalEnd":stamp(end),"expectedFullWindows":total,
            "windowsWithRun":started,"windowsWithSameWindowSuccess":success,
            "windowsWithoutRun":total-started,"sameWindowSuccessFraction":success/total if total else None,
            "sourceAvailability":"not measured; no exclusions applied","slots":slots}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--runs",type=Path,required=True)
    p.add_argument("--start",required=True)
    p.add_argument("--end",required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=json.loads(a.runs.read_text())
    rows=checked_pages(raw)
    result=audit(rows,utc(a.start),utc(a.end))
    result["historyCompleteness"]={"apiPageCountsMatched":True,"uniqueRunCount":len(rows),
                                  "queryScopeVerified":False}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="slots"},indent=2))

if __name__=="__main__":
    main()
