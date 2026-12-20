from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_valley as a

T=datetime(2026,12,1,tzinfo=timezone.utc)
H=timedelta(hours=1)


def row(i):
    t=T+i*24*H
    return dict(start=t,station="DP",issued=t-H,features_received=t-2*H,source="forecast",
                episode=str(i),qc_received=t+50*H,qc="V",target=-3.,M1=1.,
                gradient=2.,wind_ms=1.,solar_wm2=0.)


class Valley(unittest.TestCase):
    def test_detector(self):
        cold=dict(DP=-4,Z3=0,Z9=-2,ZD=-5)
        series=[(T+i*a.STEP,cold) for i in [0,1,2,3,5]]
        states=list(a.detector(series+[(T+6*a.STEP,{})]))
        self.assertEqual(states[3][1],"PERSISTENT_COLD_POOL_PROXY")
        self.assertEqual(states[4][1],"INVERTED_CONTRAST")
        self.assertIsNone(states[5][1])
        with self.assertRaises(ValueError):list(a.detector(series*2))

    def test_training(self):
        train=[row(i) for i in range(-10,-3)]
        fit=a.fit_m3(train,T)
        test=row(1)
        self.assertAlmostEqual(a.m3(test,fit),-3.)
        self.assertIsNone(a.m3(dict(test,solar_wm2=None),fit))
        self.assertIsNone(a.m3(test,a.fit_m3(train[:6],T)))
        self.assertIsNone(a.m3(test,a.fit_m3([dict(r,episode='one') for r in train],T)))
        with self.assertRaises(ValueError):a.fit_m3([test],T)
        with self.assertRaises(ValueError):a.fit_m3([dict(train[0],source="observation")],T)
        with self.assertRaises(ValueError):a.m3(dict(test,episode="-6"),fit)
        with self.assertRaises(ValueError):a.m3(dict(test,features_received=test["start"]),fit)
        report=a.evaluate_m3([test,dict(row(2),qc="T"),dict(row(3),wind_ms=None)],fit)
        self.assertEqual((report["available"],report["paired"]["n"]),(2,1))

    def test_pressure(self):
        self.assertAlmostEqual(a.pressure(900,1100,1100,0,0),900)
        self.assertTrue(740<a.pressure(900,1100,2500,0,-8)<780)
        self.assertIsNone(a.pressure(None,1100,2500,0,-8))
        bounds=a.tw_range(0,70,[750,800])
        self.assertTrue(bounds[0]<bounds[1]<0)
        self.assertIsNone(a.tw_range(0,70,[None,800]))

    def test_windows(self):
        ts=[T+i*a.STEP for i in range(10)]
        w=a.windows(ts,[(-5,-4)]*8+[(-5,-3),None],-4)
        self.assertEqual(w["all_scenarios"][0][1],4)
        self.assertEqual(w["any_scenario"][0][1],4.5)
        self.assertFalse(a.runs(ts,[True]*4+[None]+[True]*5))
        self.assertFalse(a.runs(ts[:4]+ts[5:],[True]*9))
        with self.assertRaises(ValueError):a.windows(ts,[(-2,-5)]*10,-4)

    def test_features(self):
        x=a.features(4,0,0)
        for args in [(2,0,0),(4,2,0),(4,0,300)]:
            self.assertLess(a.features(*args)[-1],x[-1])
