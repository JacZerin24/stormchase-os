import json
import unittest
from unittest.mock import Mock
from datetime import timedelta
from tools.hrrr_cadence_audit import utc,stamp
from tools.hrrr_publisher_guard import evaluate
from tools.hrrr_public_reliability import SUCCESS

NOW=utc("2026-12-18T07:16:00Z")
SLOT="2026-12-18T06:48:00Z"
TARGET="2026-12-18T07:00:00Z"

def fixtures(valid=TARGET):
    def read(_):
        return json.dumps({"schema":"stormchase-hrrr-pages-catalog/1",
            "snapshots":[{"validAt":valid}]}).encode(),{"status":200}
    def check(now):
        return {"result":SUCCESS,"latestValidAt":valid,"checkedAt":stamp(now),
                "assetIntegrityVerified":True,"snapshotCount":1,
                "verifiedSnapshotMembershipVersion":1,"verifiedSnapshotValidTimes":[valid]}
    return read,check

def never_read(_): raise AssertionError("unexpected read")
def never_check(**_): raise AssertionError("unexpected full probe")

class GuardTests(unittest.TestCase):
    def invoke(self,event="schedule",ref="refs/heads/main",slot="",now=NOW,read=None,check=None,clock=None):
        r,c=fixtures()
        return evaluate(event,ref,slot,now=now,read_fn=read or r,check_fn=check or c,
                        clock=clock or (lambda:now+timedelta(seconds=2)))
    def test_verified_target_skips_both_scheduled_and_tagged_fallback(self):
        for e,s in (("schedule",""),("workflow_dispatch",SLOT)):
            with self.subTest(event=e):
                r=self.invoke(event=e,slot=s)
                self.assertTrue(r["skip"])
                self.assertEqual(r["reason"],"verified_target_already_delivered")
    def test_manual_and_push_never_suppress(self):
        read=Mock(side_effect=never_read)
        for e in ("workflow_dispatch","push"):
            self.assertEqual(self.invoke(event=e,read=read)["skip"],False)
        self.assertEqual(self.invoke(ref="refs/heads/dev",read=read)["skip"],False)
        read.assert_not_called()
    def test_expired_or_invalid_fallback_not_reported_success(self):
        for s in ("2026-12-18T05:48:00Z","2026-12-18T06:49:00Z","bad"):
            with self.subTest(slot=s),self.assertRaises(ValueError):
                self.invoke(event="workflow_dispatch",slot=s,read=never_read)
    def test_wrong_headline_precheck_avoids_full_probe(self):
        read,_=fixtures("2026-12-18T06:00:00Z")
        check=Mock(side_effect=never_check)
        r=self.invoke(read=read,check=check)
        check.assert_not_called()
        self.assertEqual(r["reason"],"preferred_target_not_headline")
        self.assertFalse(r["skip"])
    def test_legacy_or_missing_membership_does_not_skip(self):
        _,check=fixtures()
        def legacy(now):
            r=check(now)
            del r["verifiedSnapshotMembershipVersion"]
            del r["verifiedSnapshotValidTimes"]
            return r
        self.assertEqual(self.invoke(check=legacy)["reason"],"target_membership_unverified")
    def test_changed_or_failed_probe_does_not_skip(self):
        _,check=fixtures()
        def changed(now):
            return dict(check(now),latestValidAt="2026-12-18T08:00:00Z")
        def failed(now):
            return dict(check(now),result="failed",assetIntegrityVerified=False)
        self.assertFalse(self.invoke(check=changed)["skip"])
        self.assertFalse(self.invoke(check=failed)["skip"])
    def test_new_preferred_hour_no_skip_and_no_read(self):
        read=Mock(side_effect=never_read)
        self.assertEqual(self.invoke(now=utc("2026-12-18T07:30:00Z"),read=read)["reason"],"preferred_target_advanced")
        read.assert_not_called()
    def test_probe_late_or_reversed_clock(self):
        self.assertEqual(self.invoke(clock=lambda:utc("2026-12-18T07:30:00Z"))["reason"],"preflight_crossed_target_boundary")
        self.assertEqual(self.invoke(clock=lambda:NOW-timedelta(seconds=1))["reason"],"clock_uncertain")
    def test_network_error_preserves_normal_work(self):
        def unavailable(_):raise OSError("private error text")
        r=self.invoke(read=unavailable)
        self.assertFalse(r["skip"])
        self.assertEqual(r["reason"],"preflight_evidence_unavailable")
        self.assertNotIn("private error text",json.dumps(r))
    def test_stale_probe_timestamp_rejected_even_when_hashes_match(self):
        _,check=fixtures()
        self.assertEqual(self.invoke(check=lambda now:dict(check(now),checkedAt=stamp(now-timedelta(hours=1))))["reason"],"probe_timestamp_unbound")

if __name__=="__main__":unittest.main()
