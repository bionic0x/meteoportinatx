import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_replay import Patch,replay
from alp_surface_energy import Pack,SIGMA
from alp_resource_constraints import Reservoir,Circuit

class ReplayTests(unittest.TestCase):
    def run_case(self,n=72,storage=1000,**kw):
        patch=Patch("p",1000,400,30,2,Pack(80,0,0),False)
        reservoir=Reservoir(storage,1000,0,0,100)
        circuit=Circuit("c",100,100,.8,100)
        hours=[]
        for i in range(n):
            hours.append(dict(valid_at=(datetime(2026,12,17,tzinfo=timezone.utc)+timedelta(hours=i)).isoformat(),
                              refill_m3h=0,max_site_kw=1000,
                              patches={"p":dict(natural_solid_kg_m2=0,forecast_loss_cm=0,
                                  machine=dict(id="p",circuit="c",max_flow_m3h=100,min_flow_m3h=1,machine_kw=20,retention=.8,priority=1),
                                  energy=dict(sw=0,lw=SIGMA*273.15**4,surface_c=0,albedo=.8,sensible=0,latent=0,ground=0,rain_heat=0,vapor_kg=0))}))
        if kw.get("gap"):
            hours[1]["valid_at"]=hours[0]["valid_at"]
        if kw.get("rain"):
            hours[0]["patches"]["p"]["energy"]["rain_heat"]=1
        return replay([patch],reservoir,[circuit],hours)
    def test_72h(self):
        r=self.run_case()
        self.assertEqual(len(r["hours"]),72)
        self.assertAlmostEqual(r["totals"]["water_m3"],50)
        self.assertAlmostEqual(r["hours"][-1]["patches"]["p"]["depth_cm"],30)
        self.assertAlmostEqual(r["mass_residual_kg"],0)
        self.assertAlmostEqual(r["water_residual_m3"],0)
        self.assertAlmostEqual(r["production_residual_kg"],0)
    def test_240h(self):
        self.assertEqual(len(self.run_case(240)["hours"]),240)
    def test_stop(self):
        r=self.run_case(2)
        self.assertEqual(r["hours"][1]["dispatch"]["withdrawal_m3"],0)
    def test_water_limit(self):
        r=self.run_case(4,storage=10)
        self.assertAlmostEqual(r["totals"]["water_m3"],10)
        self.assertAlmostEqual(r["hours"][-1]["storage_m3"],0)
    def test_gap(self):
        with self.assertRaises(ValueError):
            self.run_case(2,gap=True)
    def test_rain(self):
        with self.assertRaises(ValueError):
            self.run_case(2,rain=True)
