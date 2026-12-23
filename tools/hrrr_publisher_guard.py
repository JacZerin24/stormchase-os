"""Conservative HRRR duplicate-publisher preflight. Read-only, opt-in draft.

A skip is permitted only for the preferred valid hour already delivered and
hash-verified. Unknown, missing or stale evidence never suppresses work.
Explicit manual runs and non-main runs bypass this guard.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import json

from tools.hrrr_cadence_audit import floor_slot, stamp, utc
from tools.hrrr_public_reliability import verified_membership, SUCCESS
from tools.pages_live_hrrr_probe import read, check


def preferred(now):
    return now.replace(minute=0, second=0, microsecond=0) + (
        timedelta(hours=1) if now.minute >= 30 else timedelta()
    )


def evaluate(event, ref, fallback_slot, *, now, read_fn=read, check_fn=check,
             clock=lambda: datetime.now(timezone.utc)):
    if now.tzinfo is None or now.utcoffset() != timedelta():
        raise ValueError("UTC clock required")
    slot = floor_slot(now)
    target = slot + timedelta(minutes=12)
    base = dict(slot=stamp(slot), targetValidAt=stamp(target), checkedAt=stamp(now))

    def decision(skip, reason, **extra):
        return dict(base, skip=skip, reason=reason, **extra)

    if ref != "refs/heads/main" or event not in ("schedule", "workflow_dispatch"):
        return decision(False, "non_automated_main_publisher")
    if event == "workflow_dispatch":
        if not fallback_slot:
            return decision(False, "manual_dispatch")
        # Explicit fallback requests identify a single original slot.
        # Bad or expired requests must not masquerade as successful skips.
        try:
            requested = utc(fallback_slot)
            if stamp(requested) != fallback_slot or requested != floor_slot(requested):
                raise ValueError("Noncanonical fallback slot")
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("Malformed fallback slot") from exc
        if requested != slot:
            raise ValueError("Fallback request no longer belongs to current slot")
    # The inventory pipeline prefers the nearest whole hour, switching at :30.
    # Do not suppress a request for that later target based on old slot evidence.
    if target != preferred(now):
        return decision(False, "preferred_target_advanced")

    try:
        raw, info = read_fn("latest.json")
        latest = json.loads(raw)
        if info.get("status") != 200 or latest.get("schema") != "stormchase-hrrr-pages-catalog/1":
            return decision(False, "precheck_unknown")
        snapshots = latest.get("snapshots")
        if not isinstance(snapshots, list) or not snapshots or not isinstance(snapshots[0], dict):
            return decision(False, "precheck_unknown")
        if snapshots[0].get("validAt") != stamp(target):
            return decision(False, "preferred_target_not_headline")
        # A catalog name alone is not evidence. A separate full probe has to
        # verify the current catalog, all asset hashes, paired cycles and age.
        result = check_fn(now=now)
        end = clock()
        if end.tzinfo is None or end.utcoffset()!=timedelta() or not now <= end:
            return decision(False, "clock_uncertain")
        if floor_slot(end) != slot or preferred(end) != target:
            return decision(False, "preflight_crossed_target_boundary")
        if result.get("checkedAt") != stamp(now):
            return decision(False, "probe_timestamp_unbound")
        if result.get("result") != SUCCESS or result.get("assetIntegrityVerified") is not True:
            return decision(False, "probe_not_verified")
        if result.get("latestValidAt") != stamp(target):
            return decision(False, "headline_changed")
        if not -timedelta(hours=1) <= end-target <= timedelta(hours=3):
            return decision(False, "age_outside_gate")
        if verified_membership(result,target) != "present":
            return decision(False, "target_membership_unverified")
        return decision(True, "verified_target_already_delivered", verifiedAt=stamp(end))
    except Exception:
        # No raw upstream response, private data, or error traceback. Lack of
        # positive evidence must continue the prior publisher path.
        return decision(False, "preflight_evidence_unavailable")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--event", required=True)
    p.add_argument("--ref", required=True)
    p.add_argument("--fallback-slot", default="")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        result=evaluate(a.event,a.ref,a.fallback_slot,now=datetime.now(timezone.utc))
    except ValueError as exc:
        # Only locally generated validation errors are handled here.
        print(json.dumps({"skip":False,"reason":str(exc)}))
        return 2
    a.out.write_text(json.dumps(result,sort_keys=True)+"\n")
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
