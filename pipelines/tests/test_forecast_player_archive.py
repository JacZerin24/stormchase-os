import unittest
from pipelines.forecast_player_archive import entry,RUN

class Tests(unittest.TestCase):
    def test_temp(self):
        body=b"1:0:d=2026122400:TMP:2 m above ground:3 hour fcst:\n2:100:d=2026122400:REFC:entire atmosphere:3 hour fcst:\n"
        self.assertEqual(entry(body,RUN,3,"temperature",200)[:2],(0,99))
        self.assertEqual(entry(body,RUN,3,"reflectivity",200)[:2],(100,199))
    def test_probability(self):
        body=b"1:0:d=2026122400:MXUPHL:5000-2000 m above ground:3 hour fcst:prob >75:prob fcst 0/14:Neighborhood Probability\n2:40:d=2026122400:REFC:entire atmosphere (considered as a single layer):3 hour fcst:prob >40:prob fcst 0/14:Neighborhood Probability\n"
        self.assertEqual(entry(body,RUN,3,"uh75",100)[:2],(0,39))
        self.assertEqual(entry(body,RUN,3,"refc40",100)[:2],(40,99))
        with self.assertRaises(ValueError):entry(body,RUN,3,"reflectivity",100)
    def test_wrong_cycle_lead_and_shared(self):
        body=b"1:0:d=2026122400:TMP:2 m above ground:3 hour fcst:\n2:0:d=2026122400:REFC:entire atmosphere:3 hour fcst:\n"
        for b,lead in ((body,3),(body.replace(b"2026122400",b"2026122401"),3),(body,4)):
            with self.assertRaises(ValueError):entry(b,RUN,lead,"temperature",100)
    def test_missing_end(self):
        with self.assertRaises(ValueError):entry(b"1:0:d=2026122400:TMP:2 m above ground:3 hour fcst:\n",RUN,3,"temperature")
if __name__=="__main__":unittest.main()
