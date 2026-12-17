import unittest
from tools.hrrr_cadence_audit import audit,utc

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

if __name__=="__main__": unittest.main()
