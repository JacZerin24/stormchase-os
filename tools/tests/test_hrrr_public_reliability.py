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
                     "latestValidAt":stamp(valid or (slot+timedelta(minutes=12)))}}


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
