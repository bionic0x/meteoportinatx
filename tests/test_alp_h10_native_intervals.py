import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_native_intervals import replay
from alp_surface_energy import Pack, step

class NativeIntervals(unittest.TestCase):
    def spec(self, model="IFS025"):
        start="2026-12-18T15:00:00Z"
        end="2026-12-18T18:00:00Z" if model=="IFS025" else "2026-12-18T16:00:00Z"
        cycle="2026-12-18T06:00:00Z"
        row=dict(model=model,cycle_utc=cycle,native_cell=[42.5,2.0],start_utc=start,end_utc=end,
                 radiation_basis="native_interval_mean",source_sha256={"sw":["a"*64],"lw":["b"*64]},
                 flux=dict(sw=100,lw=300,surface_c=0,albedo=.5,sensible=0,latent=0,ground=0,rain_heat=0),
                 hypothesis_fields=["albedo","ground","latent","sensible","surface_c"],vapor_kg_m2=0,
                 excluded_processes=["precipitation","snowmaking","compaction"])
        return dict(schema="alp-h10-native-interval-input/1",basis="conditional_scenario",
                    model=model,cycle_utc=cycle,native_cell=[42.5,2.0],initial_pack=dict(ice=100,liquid=0,cold=0),
                    initial_basis="hypothesis",initial_valid_at=start,intervals=[row])
    def test_native_three_hour(self):
        r=replay(self.spec())
        self.assertEqual(len(r["intervals"]),1)
        self.assertEqual(r["native_duration_seconds"],10800)
        self.assertAlmostEqual(r["mass_residual_kg_m2"],0)
        self.assertAlmostEqual(r["intervals"][0]["energy"]["energy_residual_j_m2"],0)
    def test_native_hour(self):
        a=self.spec("GFS025")
        r=replay(a)
        end,ledger=step(Pack(**a["initial_pack"]),**a["intervals"][0]["flux"],vapor_kg=0)
        self.assertAlmostEqual(r["intervals"][0]["pack"]["ice"],end.ice)
        self.assertEqual(r["totals"]["net_j_m2"],ledger["net_j_m2"])
    def test_no_hourly_api_change(self):
        with self.assertRaises(ValueError):
            step(Pack(100,0,0),**self.spec()["intervals"][0]["flux"],vapor_kg=0,dt=10800)
    def test_reject_gap(self):
        a=self.spec()
        a["intervals"][0]["start_utc"]="2026-12-18T14:00:00Z"
        with self.assertRaises(ValueError):
            replay(a)
    def test_reject_model_mix(self):
        a=self.spec()
        a["intervals"][0]["model"]="GFS025"
        with self.assertRaises(ValueError):
            replay(a)
    def test_reject_interval_only(self):
        a=self.spec()
        a["intervals"][0]["flux"]["sw"]=None
        with self.assertRaises(ValueError):
            replay(a)
    def test_reject_grid_observation_claim(self):
        a=self.spec()
        a["initial_basis"]="observed"
        with self.assertRaises(ValueError):
            replay(a)
    def test_reject_rain(self):
        a=self.spec()
        a["intervals"][0]["flux"]["rain_heat"]=1
        with self.assertRaises(ValueError):
            replay(a)
