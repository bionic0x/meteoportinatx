import sys
import unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from nivo_hourly_adaptation import wetbulb,summary

class Hourly(unittest.TestCase):
    def test_saturated(self):
        self.assertAlmostEqual(wetbulb(-5,100,800),-5,places=6)
    def test_gaps(self):
        start=datetime(2020,1,1,tzinfo=timezone.utc)
        times=[start+timedelta(hours=i) for i in range(8)]
        r=summary({t:-5 for t in times if t!=times[3]},times,-4,0)
        self.assertEqual(r["known_hour_labels"],7)
        self.assertEqual(r["runs_at_least_four_labels"],1)
        self.assertEqual(r["longest_run_labels"],4)
        self.assertFalse(r["interval_duration_certified"])

if __name__=="__main__":
    unittest.main()
