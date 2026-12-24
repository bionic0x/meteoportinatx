import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_staged import META, available, snapshot, profile
from archive_store import LocalStore
from alp_shadow_eval import H, train, evaluate, observations, utc, predict

T = utc("2026-12-20T00:00Z")
META_OK = dict(last_run_initialisation_time=int(T.timestamp()),
               last_run_availability_time=int((T+8*H).timestamp()),
               last_run_modification_time=int((T+8*H).timestamp()))


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = LocalStore(tmp.name)

    def test_windows_and_reuse(self):
        calls = []
        def get(url):
            calls.append(url)
            return b"[]"
        r = snapshot(self.store,T,get,lambda:T)
        self.assertEqual(list(r["days_by_min_age_h"].values()),
                         ["2026-12-17","2026-12-15","2026-12-12","2026-12-05"])
        self.assertEqual(snapshot(self.store,T+H,get),r)
        self.assertEqual(len(calls),1)
        self.assertEqual(r["rows"],0)

    def test_truncation(self):
        with self.assertRaises(ValueError):
            snapshot(self.store,T,lambda _:json.dumps([{}]*1000).encode(),lambda:T)

    def test_unavailable_never_calls_forecast(self):
        calls = []
        def get(url):
            calls.append(url)
            return json.dumps(META_OK).encode()
        r = profile(self.store,T,"ZD",get,lambda:T+7*H)
        self.assertEqual(r["status"],"NOT_AVAILABLE")
        self.assertEqual(calls,[META])
        self.assertFalse(available(META_OK,T+6*H,T+10*H))
        self.assertFalse(available({},T,T+9*H))
        self.assertFalse(available(META_OK,T,T+19*H))

    def test_cycle_change(self):
        data = iter([META_OK,{},dict(META_OK,last_run_initialisation_time=0)])
        r = profile(self.store,T,"ZD",lambda _:json.dumps(next(data)).encode(),lambda:T+9*H)
        self.assertEqual(r["status"],"UNKNOWN")
        self.assertEqual(profile(self.store,T,"ZD",lambda _:self.fail()),r)

    def test_pairs(self):
        rows = [dict(codi_estacio="DP",codi_variable="32",codi_estat="V",codi_base="SH",
                     data_lectura=(T+i*H/2).isoformat(),valor_lectura=i) for i in range(2)]
        self.assertEqual(observations(rows,T+49*H),{("DP",T):.5})
        self.assertFalse(observations(rows,T+48*H))
        self.assertFalse(observations(rows+rows,T+50*H))
        rows[0]["codi_estat"]="T"
        self.assertFalse(observations(rows,T+50*H))

    def test_das_independent_and_no_extrapolation(self):
        row = dict(elevation=2061,utc_offset_seconds=0,hourly_units={"temperature_2m":"°C"},
                   hourly=dict(time=[(T+i*H).isoformat() for i in range(3)],temperature_2m=[1,2,3]))
        items = predict(row,"DP",T)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]["reason"],"BELOW_MODEL_SURFACE")
        self.assertIsNone(items[0]["M2_1650"])

    def test_chronology(self):
        def sample(t):
            return dict(start=t,issued=t-H,qc_received=t+50*H,target=-3.,
                        station="DP",M0=0.,M1=1.,M2=None,M2_1650=None)
        history=[sample(T-i*24*H) for i in range(3,10)]
        fit=train(history,T)
        test=sample(T+H)
        report=evaluate([test],fit)
        self.assertEqual(report["das"]["mae"]["M3"],0)
        self.assertEqual(report["all_methods"]["n"],0)
        self.assertEqual(evaluate([test],train(history[:2],T))["das"]["n"],0)
        with self.assertRaises(ValueError): train([test],T)
        with self.assertRaises(ValueError): evaluate(history,fit)
        with self.assertRaises(ValueError): evaluate([test,test],fit)

    def test_selective_coverage(self):
        def row(i, strict, shadow, y):
            return dict(station="ZD",start=T+i*H,issued=T,qc_received=T+60*H,
                        M0=3.,M1=1.,M2=strict,M2_1650=shadow,target=y)
        s=evaluate([row(1,1.,1.,0.),row(2,None,3.,4.),
                    row(3,None,None,7.),row(4,1.,1.,None)],(T,{}))
        a=s["common_support"]
        self.assertEqual((a["expected"],a["observed"]),(4,3))
        self.assertEqual((a["available"]["M2"],a["available"]["M2_1650"]),(2,3))
        self.assertEqual(a["strict_and_shadow"]["n"],1)
        self.assertEqual(a["recovered"]["metrics"]["M2_1650"]["bias"],-1)
        self.assertEqual(a["rejected_baseline"]["metrics"]["M0"]["mae"],4)
        self.assertEqual(a["complete"]["n"],0)
        self.assertEqual(s["station_period"]["ZD_night"],a)
