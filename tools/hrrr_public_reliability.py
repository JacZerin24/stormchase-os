"""Offline draft evaluator for public HRRR sampling, not a monitor or uptime claim."""
import argparse
from datetime import timedelta
import json
from pathlib import Path

from tools.hrrr_cadence_audit import HOUR, floor_slot, stamp, utc

SAMPLE_TAIL = timedelta(minutes=10)
VALID_OFFSET = timedelta(minutes=12)
WEEK_WINDOWS = 168
SUCCESS = "public_HTTP200_and_content_hash_verified"


def verified_membership(probe, target):
    """Return explicit catalog membership only for an integrity-verified full probe.

    Legacy observations did not record a full member list. They stay unknown,
    even if the headline matches the target.
    """
    if probe.get("result") != SUCCESS or probe.get("assetIntegrityVerified") is not True:
        return "unknown"
    version = probe.get("verifiedSnapshotMembershipVersion")
    values = probe.get("verifiedSnapshotValidTimes")
    if version is None and values is None:
        return "unknown"
    if type(version) is not int or version != 1 or not isinstance(values,list) or not 1<=len(values)<=6:
        raise ValueError("Unrecognized verified catalog membership evidence")
    if type(probe.get("snapshotCount")) is not int or probe["snapshotCount"] != len(values):
        raise ValueError("Verified membership count mismatch")
    if not all(isinstance(v,str) for v in values):
        raise ValueError("Malformed verified snapshot time")
    valid_times = [utc(v) for v in values]
    if (any(t != t.replace(minute=0,second=0,microsecond=0) for t in valid_times)
        or any(a<=b for a,b in zip(valid_times,valid_times[1:]))
        or valid_times[0]!=utc(probe["latestValidAt"])):
        raise ValueError("Verified membership does not match ordered catalog headline")
    return "present" if target in valid_times else "absent"


def assess(start, end, samples):
    """One nominated public observation per window; do not select the best retry."""
    if start != floor_slot(start) or end != floor_slot(end) or not start < end <= start + 31 * HOUR * 24:
        raise ValueError("Provide aligned :48 UTC bounds between 1 hour and 31 days")
    count = (end-start) // HOUR
    by_slot = {}
    for sample in samples:
        sampled = utc(sample["observedAt"])
        slot = floor_slot(sampled)
        if not start <= slot < end or sampled < slot + HOUR - SAMPLE_TAIL:
            raise ValueError("Public observation outside the last ten minutes of its window")
        if slot in by_slot:
            raise ValueError("Multiple nominated observations for one window")
        probe = sample["probe"]
        started = utc(probe["checkedAt"])
        if not slot <= started <= sampled:
            raise ValueError("Probe start must precede observation within the same window")
        by_slot[slot] = (sampled, probe)

    windows = []
    for index in range(count):
        slot = start + index * HOUR
        target = slot + VALID_OFFSET
        chosen = by_slot.get(slot)
        state = "missing_observation"
        membership = "unknown"
        headline = None
        if chosen:
            sampled, probe = chosen
            if probe["result"] == "failed":
                state = "probe_failed"
            elif probe["result"] != SUCCESS or probe.get("assetIntegrityVerified") is not True:
                raise ValueError("Unrecognized or unverified probe result")
            else:
                valid = utc(probe["latestValidAt"])
                headline = "aligned" if valid == target else ("ahead" if valid > target else "behind")
                membership = verified_membership(probe,target)
                if not -HOUR <= sampled - valid <= 3 * HOUR:
                    state = "public_age_outside_gate"
                elif membership == "unknown":
                    state = "target_membership_unknown"
                else:
                    state = "served" if membership == "present" else "expected_valid_hour_not_served"
        windows.append({"slotStart": stamp(slot), "targetValidAt": stamp(target),
                        "state": state, "targetMembership": membership, "headlineRelation": headline, "observedAt": stamp(chosen[0]) if chosen else None,
                        "failureKind": chosen[1].get("failureKind") if state == "probe_failed" else None})

    distinct = {name: sum(w["state"] == name for w in windows) for name in (
        "served", "probe_failed", "public_age_outside_gate",
        "expected_valid_hour_not_served", "target_membership_unknown", "missing_observation")}
    # The sample file alone does not prove independent collection, source
    # readiness, browser stale-state behavior or continuous availability.
    return {"scope":"one public asset observation per hourly window; not uptime",
            "windowCounts":distinct, "expectedWindows":count,
            "servedFractionAllWindows":distinct["served"]/count,
            "sevenDaySamplingCoverage":count >= WEEK_WINDOWS and not distinct["missing_observation"],
            "allWindow95PercentTargetMet":distinct["served"] * 100 >= count * 95,
            "sourceReadiness":"not measured; no exclusions applied",
            "productionReliabilityGate":"not assessed by this report", "windows":windows}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = assess(utc(args.start), utc(args.end), json.loads(args.samples.read_text()))
    args.out.write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    main()
