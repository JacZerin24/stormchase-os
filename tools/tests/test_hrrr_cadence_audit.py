import unittest
from tools.hrrr_cadence_audit import audit,checked_pages,utc

def at(s): return utc("2026-12-16T"+s+"Z")
def run(i,created,finished,status="completed",conclusion="success",branch="main"):
    return {"id":i,"head_branch":branch,"event":"schedule","created_at":at(created).isoformat(),
            "updated_at":at(finished).isoformat(),"status":status,"conclusion":conclusion}

class CadenceTests(unittest.TestCase):
    def test_missing_windows_are_denominator(self):
        r=audit([run(1,"10:49:00","10:51:00"),run(2,"12:55:00","13:49:00")],at("10:48:00"),at("13:48:00"))
        self.assertEqual(r["expectedFullWindows"],3)
        self.assertEqual(r["windowsWithRun"],2)
        self.assertEqual(r["windowsWithSameWindowSuccess"],1)
        self.assertAlmostEqual(r["sameWindowSuccessFraction"],1/3)
    def test_partial_windows_excluded(self):
        r=audit([],at("10:50:00"),at("13:15:00"))
        self.assertEqual(r["expectedFullWindows"],1)
    def test_boundary_and_non_main(self):
        r=audit([run(1,"11:48:00","12:48:00"),run(2,"12:48:00","12:50:00",branch="feature")],at("11:48:00"),at("13:48:00"))
        self.assertEqual(r["windowsWithRun"],1)
        self.assertEqual(r["windowsWithSameWindowSuccess"],0)
    def test_multiple_runs_count_one_window(self):
        r=audit([run(1,"10:48:00","10:50:00"),run(2,"11:00:00","11:02:00")],at("10:48:00"),at("11:48:00"))
        self.assertEqual(r["windowsWithSameWindowSuccess"],1)
    def test_duplicates_rejected(self):
        r=run(1,"10:48:00","10:50:00")
        with self.assertRaises(ValueError): audit([r,r],at("10:48:00"),at("11:48:00"))
    def test_no_complete_windows(self):
        r=audit([],at("10:49:00"),at("11:00:00"))
        self.assertIsNone(r["sameWindowSuccessFraction"])

class CaptureTests(unittest.TestCase):
    def test_multiple_pages_reconcile_count(self):
        self.assertEqual(checked_pages([
            {"total_count":2,"workflow_runs":[{"id":1}]},
            {"total_count":2,"workflow_runs":[{"id":2}]},
        ]), [{"id":1},{"id":2}])

    def test_complete_empty_result_is_valid(self):
        self.assertEqual(checked_pages({"total_count":0,"workflow_runs":[]}), [])

    def test_missing_page_does_not_turn_into_missed_windows(self):
        with self.assertRaisesRegex(ValueError, "Incomplete capture"):
            checked_pages({"total_count":2,"workflow_runs":[{"id":1}]})

    def test_count_drift_and_search_cap_rejected(self):
        with self.assertRaisesRegex(ValueError, "counts changed"):
            checked_pages([{"total_count":1,"workflow_runs":[{"id":1}]},
                           {"total_count":2,"workflow_runs":[{"id":2}]}])
        with self.assertRaisesRegex(ValueError, "search cap"):
            checked_pages({"total_count":1000,"workflow_runs":[]})

    def test_duplicate_or_malformed_id_rejected_before_filtering(self):
        row={"id":1,"head_branch":"feature"}
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            checked_pages({"total_count":2,"workflow_runs":[row,row]})
        with self.assertRaisesRegex(ValueError, "positive integer ID"):
            checked_pages({"total_count":1,"workflow_runs":[{"id":True}]})

if __name__=="__main__": unittest.main()
