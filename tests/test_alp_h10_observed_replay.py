import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_observed_replay import build
from alp_surface_energy import SIGMA

class ObservedReplayTests(unittest.TestCase):
    def setUp(self):
        self.obs=dict(schema="alp-snow-observations/1",records=[dict(piste_id="p",kind="instrumental",qc="PASS",
            representativeness="direct_piste_sample",source="synthetic fixture",observation_id="x",
            observed_at="2026-12-17T00:00:00Z",available_at="2026-12-17T00:00:00Z",
            depth_cm=30,solid_density_kg_m3=400,liquid_mm=0,depth_uncertainty_cm=2,
            density_uncertainty_kg_m3=20,liquid_uncertainty_mm=0)])
        self.s=dict(schema="alp-h10-observed-replay-input/1",basis="scenario",as_of="2026-12-17T00:00:00Z",
            patches=[dict(id="p",piste_id="p",representativeness="sample_footprint_scenario",area_m2=1,
                          target_cm=30,restart_margin_cm=2,running=False,thermal_basis="hypothesis",bulk_cold_k=0)],
            reservoir=dict(storage_m3=0,capacity_m3=100,reserve_m3=0,refill_m3h=0,max_withdrawal_m3h=0),
            circuits=[dict(id="c",max_flow_m3h=0,head_m=100,pump_efficiency=.8,max_pump_kw=0)],
            hours=[dict(valid_at="2026-12-17T01:00:00Z",refill_m3h=0,max_site_kw=0,
                patches={"p":dict(natural_solid_kg_m2=0,forecast_loss_cm=0,
                    machine=dict(id="p",circuit="c",max_flow_m3h=0,min_flow_m3h=0,machine_kw=0,retention=.8,priority=1),
                    energy=dict(sw=0,lw=SIGMA*273.15**4,surface_c=0,albedo=.8,sensible=0,latent=0,ground=0,rain_heat=0,vapor_kg=0))})])
    def run_case(self):
        return build(json.dumps(self.s).encode(),json.dumps(self.obs).encode())
    def test_initialization(self):
        r=self.run_case()
        self.assertAlmostEqual(r["hours"][0]["patches"]["p"]["depth_cm"],30)
        self.assertEqual(r["initial_provenance"][0]["observation_id"],"x")
        self.assertFalse(r["uncertainty_propagated"])
    def test_future_availability(self):
        self.obs["records"][0]["available_at"]="2026-12-17T00:01:00Z"
        with self.assertRaises(ValueError):
            self.run_case()
    def test_stale(self):
        self.obs["records"][0]["observed_at"]="2026-12-16T23:00:00Z"
        with self.assertRaises(ValueError):
            self.run_case()
    def test_no_spatial_extrapolation(self):
        self.s["patches"][0]["representativeness"]="whole_piste"
        with self.assertRaises(ValueError):
            self.run_case()
    def test_thermal_unknown(self):
        self.s["patches"][0]["bulk_cold_k"]=None
        with self.assertRaises(ValueError):
            self.run_case()
    def test_missing_density(self):
        self.obs["records"][0]["solid_density_kg_m3"]=None
        with self.assertRaises(ValueError):
            self.run_case()
    def test_cutoff(self):
        self.s["as_of"]="2026-12-17T00:01:00Z"
        with self.assertRaises(ValueError):
            self.run_case()
