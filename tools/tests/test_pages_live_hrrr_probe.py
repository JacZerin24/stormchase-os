import json
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from unittest.mock import patch
from urllib.error import HTTPError
from tools.pages_live_hrrr_probe import check, audit, ProbeFailure, NoRedirect

VALID="2026-12-17T03:00:00Z"
ID="20261217T03Z"
RUN="2026-12-17T01:00:00Z"
OBSERVED="2026-12-17T02:50:11Z"
ROOT=f"runs/{ID}/"
RAW=b"test asset"
DIGEST=sha256(RAW).hexdigest()

def fixtures():
    catalog={"schema":"stormchase-hrrr-pages-catalog/1","forecastSkillVerified":False,
             "updatedAt":"2026-12-17T02:51:00Z",
             "snapshots":[{"id":ID,"validAt":VALID,"runAt":RUN,"sourceObservedAt":OBSERVED,"manifest":ROOT+"candidate.json"}]}
    candidate={"schema":"stormchase-hrrr-live-candidate/1",
               "status":"geographic_QA_passed_forecast_skill_not_verified",
               "calibratedSevereWeatherProbability":False,"validAt":VALID,"latestRunAt":RUN,
               "model":"HRRR","forecastType":"model_prediction_not_observation","field":"2m_temperature",
               "crs":"EPSG:4326","bounds":[-103.0,33.0,-94.0,39.4],
               "sourceIndexObservedAt":OBSERVED,"generatedAt":"2026-12-17T02:50:42Z",
               "images":[{"key":k,"file":k+".png","cog":k+".tif","sha256":DIGEST,
                          "cogSha256":DIGEST,"sourceSha256":DIGEST,"runAt":r,"validAt":VALID,"leadHours":h,"units":"K"}
                         for k,r,h in [("older","2026-12-17T00:00:00Z",3),("newer",RUN,2)]],
               "difference":{"file":"difference.png","sha256":DIGEST}}
    return catalog,candidate

def fake_reader(catalog,candidate,corrupt=False):
    def read(path):
        if path=="latest.json": raw=json.dumps(catalog).encode()
        elif path==ROOT+"candidate.json": raw=json.dumps(candidate).encode()
        else: raw=b"corrupted" if corrupt else RAW
        return raw,{"url":path,"status":200,"bytes":len(raw)}
    return read

def at(hour,minute=0):
    return datetime(2026,12,17,hour,minute,tzinfo=timezone.utc)

class ProbeTests(unittest.TestCase):
    def test_valid_and_inclusive_age_boundary(self):
        c,m=fixtures()
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            result=check(at(6))
        self.assertEqual(result["validHourAge"],3)
        self.assertTrue(result["assetIntegrityVerified"])
        self.assertEqual(len(result["files"]),7)
        self.assertEqual(result["verifiedSnapshotMembershipVersion"],1)
        self.assertEqual(result["verifiedSnapshotValidTimes"],[VALID])

    def test_every_verified_catalog_member_is_reported_not_just_headline(self):
        from copy import deepcopy
        from datetime import timedelta
        c,m=fixtures()
        older=deepcopy(m)
        def earlier(value):
            return (datetime.fromisoformat(value.replace("Z","+00:00"))-timedelta(hours=1)).isoformat().replace("+00:00","Z")
        for name in ("validAt","latestRunAt","sourceIndexObservedAt","generatedAt"):
            older[name]=earlier(older[name])
        for image in older["images"]:
            for name in ("runAt","validAt"):
                image[name]=earlier(image[name])
        rec=deepcopy(c["snapshots"][0])
        rec["id"]="20261217T02Z"
        rec["manifest"]="runs/20261217T02Z/candidate.json"
        for name in ("validAt","runAt","sourceObservedAt"):
            rec[name]=earlier(rec[name])
        c["snapshots"].append(rec)
        def reader(path):
            if path=="latest.json": raw=json.dumps(c).encode()
            elif path==ROOT+"candidate.json": raw=json.dumps(m).encode()
            elif path==rec["manifest"]: raw=json.dumps(older).encode()
            else: raw=RAW
            return raw,{"url":path,"status":200,"bytes":len(raw)}
        with patch("tools.pages_live_hrrr_probe.read",reader):
            result=check(at(3))
        self.assertEqual(result["latestValidAt"],VALID)
        self.assertEqual(result["verifiedSnapshotValidTimes"],[VALID,older["validAt"]])
        self.assertEqual(len(result["files"]),13)

    def test_stale_report_preserves_age_and_hash_evidence_without_retry(self):
        c,m=fixtures()
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            result=audit(check_fn=lambda:check(at(6,1)),sleep_fn=lambda _:self.fail("unexpected retry"))
        self.assertEqual(result["failureKind"],"stale_forecast")
        self.assertEqual(result["latestValidAt"],VALID)
        self.assertGreater(result["validHourAge"],3)
        self.assertTrue(result["assetIntegrityVerified"])
        self.assertEqual(result["attempts"],1)

    def test_future_is_distinct(self):
        c,m=fixtures()
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            result=audit(check_fn=lambda:check(at(1)),sleep_fn=lambda _:self.fail("unexpected retry"))
        self.assertEqual(result["failureKind"],"future_invalid")

    def test_missing_cycle_is_not_success(self):
        c,m=fixtures()
        m["images"].pop()
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            result=audit(check_fn=lambda:check(at(3)))
        self.assertEqual(result["failureKind"],"invalid_catalog_or_asset")

    def test_wrong_cycle_is_not_success(self):
        c,m=fixtures()
        m["images"][0]["runAt"]=RUN
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            result=audit(check_fn=lambda:check(at(3)))
        self.assertEqual(result["failureKind"],"invalid_catalog_or_asset")

    def test_wrong_scientific_identity_is_not_accepted_with_matching_hashes(self):
        for key, val in (("model", "RAP"), ("field", "reflectivity"),
                         ("forecastType", "observation"), ("crs", "EPSG:3857")):
            with self.subTest(key=key):
                c,m=fixtures()
                m[key]=val
                with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
                    with self.assertRaisesRegex(ValueError, "geographic contract"):
                        check(at(3))

    def test_catalog_cannot_relabel_source_observation(self):
        c,m=fixtures()
        c["snapshots"][0]["sourceObservedAt"]="2026-12-17T02:50:12Z"
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            with self.assertRaisesRegex(ValueError, "source observation mismatch"):
                check(at(3))

    def test_out_of_order_generation_rejected(self):
        c,m=fixtures()
        m["generatedAt"]="2026-12-17T02:49:00Z"
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m)):
            with self.assertRaisesRegex(ValueError, "timestamps out of order"):
                check(at(3))

    def test_redirect_handler_declines_followup(self):
        with self.assertRaisesRegex(ValueError, "Unexpected redirect"):
            NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com")

    def test_hash_mismatch_is_not_success(self):
        c,m=fixtures()
        with patch("tools.pages_live_hrrr_probe.read",fake_reader(c,m,True)):
            result=audit(check_fn=lambda:check(at(3)))
        self.assertEqual(result["failureKind"],"integrity_mismatch")

    def test_http_retry_and_recovery(self):
        from unittest.mock import Mock
        fn=Mock(side_effect=[HTTPError("https://example.com",503,"unavailable",{},None),{"result":"ok"}])
        result=audit(check_fn=fn,sleep_fn=lambda _:None)
        self.assertEqual(result["attempts"],2)
        self.assertEqual(result["priorFailures"][0]["failureKind"],"http_error")

    def test_after_publish_bounded_stale_retry(self):
        from unittest.mock import Mock
        fn=Mock(side_effect=ProbeFailure("stale_forecast","stale"))
        result=audit(check_fn=fn,allow_propagation_retry=True,sleep_fn=lambda _:None)
        self.assertEqual(result["attempts"],4)
        self.assertEqual(result["result"],"failed")

if __name__=="__main__":
    unittest.main()
