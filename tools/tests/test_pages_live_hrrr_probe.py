import json
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from unittest.mock import patch
from urllib.error import HTTPError
from tools.pages_live_hrrr_probe import check, audit, ProbeFailure

VALID="2026-12-17T03:00:00Z"
ID="20261217T03Z"
RUN="2026-12-17T01:00:00Z"
ROOT=f"runs/{ID}/"
RAW=b"test asset"
DIGEST=sha256(RAW).hexdigest()

def fixtures():
    catalog={"schema":"stormchase-hrrr-pages-catalog/1","forecastSkillVerified":False,
             "updatedAt":"2026-12-17T02:51:00Z",
             "snapshots":[{"id":ID,"validAt":VALID,"runAt":RUN,"manifest":ROOT+"candidate.json"}]}
    candidate={"schema":"stormchase-hrrr-live-candidate/1",
               "status":"geographic_QA_passed_forecast_skill_not_verified",
               "calibratedSevereWeatherProbability":False,"validAt":VALID,"latestRunAt":RUN,
               "images":[{"key":k,"file":k+".png","cog":k+".tif","sha256":DIGEST,
                          "cogSha256":DIGEST,"runAt":r,"validAt":VALID,"leadHours":h,"units":"K"}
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
