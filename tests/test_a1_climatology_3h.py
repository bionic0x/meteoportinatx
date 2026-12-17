import sys
import unittest
from datetime import datetime,timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_climatology_3h as c  # noqa: E402


class ThreeHourClimatology(unittest.TestCase):
    def test_complete_zero_and_missing(self):
        t=datetime(2020,1,1,3)
        v={("s",t-timedelta(hours=i)):x for i,x in enumerate((2.0,0.0,1.0))}
        self.assertEqual(list(c.accumulate(v)),[("s",t,3.0)])
        del v[("s",t-timedelta(hours=1))]
        self.assertEqual(list(c.accumulate(v)),[])

    def test_cross_day_and_training_boundary(self):
        t=datetime(2020,2,1,0)
        v={("s",t-timedelta(hours=i)):0.0 for i in range(3)}
        self.assertEqual(list(c.accumulate(v)),[("s",t,0.0)])
        for t in (c.START,c.END):
            v={("s",t-timedelta(hours=i)):1.0 for i in range(3)}
            self.assertEqual(list(c.accumulate(v)),[])
