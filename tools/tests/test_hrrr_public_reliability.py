from datetime import timedelta
import unittest

from tools.hrrr_cadence_audit import stamp, utc
from tools.hrrr_public_reliability import assess, SUCCESS

START = utc("2026-12-17T10:48:00Z")
HOUR = timedelta(hours=1)


def sample(slot, outcome=SUCCESS, valid=None, late=55):
    return {"observedAt":stamp(slot+timedelta(minutes=late)),
            "probe":{"checkedAt":stamp(slot+timedelta(minutes=49)), "result":outcome,
                     "assetIntegrityVerified":True,
                     "latestValidAt":stamp(valid or (slot+timedelta(minutes=12))),
                     "snapshotCount":1, "verifiedSnapshotMembershipVersion":1,
                     "verifiedSnapshotValidTimes":[stamp(valid or (slot+timedelta(minutes=12)))]}}


class PublicReliabilityTests(unittest.TestCase):
    def test_missing_observation_does_not_disappear_from_denominator(self):
        report = assess(START, START+2*HOUR, [sample(START)])
        self.assertEqual(report["windowCounts"]["missing_observation"], 1)
        self.assertEqual(report["servedFractionAllWindows"], .5)
        self.assertFalse(report["sevenDaySamplingCoverage"])

    def test_still_fresh_previous_hour_is_not_new_refresh(self):
        report = assess(START, START+HOUR, [sample(START,valid=START-timedelta(minutes=48))])
        self.assertEqual(report["windowCounts"]["expected_valid_hour_not_served"], 1)

    def test_bad_public_result_is_not_source_failure(self):
        report = assess(START, START+HOUR, [sample(START,outcome="failed")])
        self.assertEqual(report["windowCounts"]["probe_failed"], 1)
        self.assertIn("no exclusions", report["sourceReadiness"])

    def test_unverified_success_is_rejected(self):
        value = sample(START)
        value["probe"]["assetIntegrityVerified"] = False
        with self.assertRaises(ValueError):
            assess(START, START+HOUR, [value])

    def test_reject_duplicate_or_mistimed_observations(self):
        for values in ([sample(START)]*2, [sample(START,late=45)], [sample(START+HOUR)]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                assess(START, START+HOUR, values)

    def test_full_synthetic_coverage_does_not_claim_production_gate(self):
        observations = [sample(START+i*HOUR) for i in range(168)]
        report = assess(START, START+168*HOUR, observations)
        self.assertTrue(report["sevenDaySamplingCoverage"])
        self.assertTrue(report["allWindow95PercentTargetMet"])
        self.assertEqual(report["productionReliabilityGate"], "not assessed by this report")

    def test_ahead_headline_with_verified_target_is_served(self):
        s=sample(START,valid=START+timedelta(minutes=72))
        s["probe"]["snapshotCount"]=2
        s["probe"]["verifiedSnapshotValidTimes"].append(stamp(START+timedelta(minutes=12)))
        r=assess(START,START+HOUR,[s])
        self.assertEqual(r["windows"][0]["headlineRelation"],"ahead")
        self.assertEqual(r["windows"][0]["targetMembership"],"present")
        self.assertEqual(r["windows"][0]["state"],"served")

    def test_ahead_without_target_is_not_served(self):
        s=sample(START,valid=START+timedelta(minutes=72))
        w=assess(START,START+HOUR,[s])["windows"][0]
        self.assertEqual(w["headlineRelation"],"ahead")
        self.assertEqual(w["targetMembership"],"absent")
        self.assertEqual(w["state"],"expected_valid_hour_not_served")

    def test_legacy_aligned_headline_is_unknown_not_absence_or_success(self):
        s=sample(START)
        del s["probe"]["verifiedSnapshotMembershipVersion"]
        del s["probe"]["verifiedSnapshotValidTimes"]
        del s["probe"]["snapshotCount"]
        r=assess(START,START+HOUR,[s])
        self.assertEqual(r["windows"][0]["headlineRelation"],"aligned")
        self.assertEqual(r["windows"][0]["state"],"target_membership_unknown")
        self.assertEqual(r["servedFractionAllWindows"],0)

    def test_membership_mismatch_and_duplicates_rejected(self):
        for values,count in [([stamp(START+timedelta(minutes=72))],1),
                             ([stamp(START+timedelta(minutes=12))]*2,2),
                             ([stamp(START+timedelta(minutes=12))],2)]:
            s=sample(START)
            s["probe"]["verifiedSnapshotValidTimes"]=values
            s["probe"]["snapshotCount"]=count
            with self.subTest(values=values,count=count),self.assertRaises(ValueError):
                assess(START,START+HOUR,[s])
