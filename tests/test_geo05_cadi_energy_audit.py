import sys
import unittest
from datetime import timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_cadi_energy_audit import START, diagnose, demand


class CadiEnergyTests(unittest.TestCase):
    def test_start_labels_not_end_labels(self):
        rows={START+timedelta(minutes=30*i):{"32":5.,"33":80.,"35":0.,"36":100.,"38":50.} for i in range(25)}
        rows[START+timedelta(hours=12)]["36"]=999.
        rows[START+timedelta(hours=12)]["35"]=5.
        rows[START+timedelta(hours=12)]["38"]=0.
        d=diagnose(rows)
        self.assertEqual(d["ghi_energy_j_m2"],4320000.)
        self.assertEqual(d["precipitation_mm"],0.)
        self.assertEqual(d["decline_mm"],50.)
        self.assertEqual(d["valid_flux_intervals"],24)

    def test_missing_support(self):
        with self.assertRaises(ValueError):
            diagnose({})

    def test_conditional_energy(self):
        a=demand(50,1938600,200,.8,0.)
        self.assertAlmostEqual(a["initial_swe_mm_assumed"],10.)
        self.assertAlmostEqual(a["fusion_energy_j_m2"],3340000.)
        self.assertAlmostEqual(a["required_net_nonshortwave_j_m2"],2952280.)
        self.assertAlmostEqual(demand(50,1938600,200,.8,-5.)["cold_content_j_m2"],105000.)
        with self.assertRaises(ValueError):
            demand(50,1938600,200,1.1,0.)
