import sys
import unittest
from datetime import datetime,timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_snowmaking import simulate,asset_series,first_layer,hourly_times
from geo05_simulador import SUPUESTOS


class TestAlpSnowmaking(unittest.TestCase):
    def setUp(self):
        self.times=[(datetime(2026,12,1)+timedelta(hours=i)).isoformat() for i in range(80)]
        self.a={"id":"node/1","estacion":"masella","tw_central":[-8]*4+[0]*76,
                "viento_ms":[0]*80,"t_central":[-5]*80,"precip_mm":[0]*80,"rad21dic":0}
        self.p=SUPUESTOS["central"]
        self.terrain={"schema":"alp-terrain/1","profiles":[{"kind":"piste","osm_id":"way/1","min_sampled_m":1800}]}

    def test_complete_layer(self):
        q=asset_series(self.a,self.p,80)
        r=first_layer(self.a,q,self.times,self.p)
        self.assertAlmostEqual(r["initial_mass_kg"],54000)
        self.assertTrue(all(v is not None and v<=54000 for v in r["retained_kg"].values()))

    def test_missing_wind(self):
        self.a["viento_ms"][0]=None
        q=asset_series(self.a,self.p,80)
        self.assertIsNone(q[0])
        self.assertIsNone(first_layer(self.a,q,self.times,self.p))

    def test_unallocated(self):
        data={"tiempos":self.times,"emitido_utc":"2026-12-01T00:00Z","activos":[self.a]}
        r=simulate(data,{},self.terrain)
        self.assertEqual(r["unallocated_guns"],1)
        self.assertIsNone(r["scenarios"]["central"][0]["piste_osm_id"])
        self.assertIsNone(r["actual_production"])

    def test_controlled_join(self):
        data={"tiempos":self.times,"emitido_utc":"2026-12-01T00:00Z","activos":[self.a]}
        assoc={"node/1":{"pista_estado":"asociada_controlada","pista_candidatas":"way/1"}}
        r=simulate(data,assoc,self.terrain)
        row=r["scenarios"]["central"][0]
        self.assertEqual(row["terrain_min_m"],1800)
        self.assertEqual(row["full_horizon_water_m3"],72)
        self.assertIsNone(row["piste_depth_cm"])

    def test_hour_gap(self):
        with self.assertRaises(ValueError):
            hourly_times([self.times[0],self.times[2]])

    def test_incomplete_retention(self):
        self.a["precip_mm"][5]=None
        r=first_layer(self.a,asset_series(self.a,self.p,80),self.times,self.p)
        self.assertIsNone(r["retained_kg"]["24"])
