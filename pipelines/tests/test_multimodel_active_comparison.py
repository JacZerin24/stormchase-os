import unittest
import numpy as np
from pipelines.multimodel_active_comparison import paired_delta,score_regions

class Tests(unittest.TestCase):
    def test_paired_delta(self):
        a=np.full((10,10),280.0)
        b=np.full((10,10),278.0)
        b[0,0]=np.nan
        d,m=paired_delta(a,b)
        self.assertAlmostEqual(m["meanRRFSMinusHRRR_K"],2)
        self.assertTrue(np.isnan(d[0,0]))
        self.assertEqual(m["pairedPixels"],99)
    def test_bad_alignment(self):
        with self.assertRaises(ValueError):paired_delta(np.zeros((2,2)),np.zeros((3,3)))
        with self.assertRaises(ValueError):paired_delta(np.ones((4,4)),np.full((4,4),np.nan))
    def test_region_rank(self):
        la=np.full(50000,34.0);lo=np.full(50000,-90.0)
        uh=np.full(50000,20.0);refc=np.full(50000,40.0)
        self.assertGreater(score_regions(la,lo,uh,refc,np.ones(50000,dtype=bool))[0]["uhPositiveCells"],0)
        with self.assertRaises(ValueError):score_regions(la,lo,uh*0,refc,np.ones(50000,dtype=bool))

if __name__=="__main__":unittest.main()
