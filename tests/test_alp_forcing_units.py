import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_forcing_units import solid_swe,partition,hourly_flux

class UnitsTests(unittest.TestCase):
    def row(self,**kw):
        return dict(model="test",point_id="p",variable="downward_longwave",cycle_at="2026-12-18T00:00:00Z",
                    valid_at="2026-12-18T01:00:00Z",value=900000,unit="J/m2",statistic="cumulative_since_cycle")|kw
    def test_swe(self):
        self.assertEqual(solid_swe(10,"cm_snow",density_kg_m3=120),12)
        self.assertEqual(solid_swe(12,"mm_SWE"),12)
    def test_unknown_density(self):
        with self.assertRaises(ValueError):
            solid_swe(10,"cm_snow")
    def test_partition(self):
        self.assertEqual(partition(5,3,2)["phase_residual_kg_m2"],0)
        with self.assertRaises(ValueError):
            partition(5,3,1)
    def test_flux(self):
        self.assertEqual(hourly_flux(self.row(),self.row(valid_at="2026-12-18T02:00:00Z",value=1800000)),250)
    def test_reset(self):
        with self.assertRaises(ValueError):
            hourly_flux(self.row(),self.row(valid_at="2026-12-18T02:00:00Z",value=0))
    def test_cycle(self):
        with self.assertRaises(ValueError):
            hourly_flux(self.row(),self.row(valid_at="2026-12-18T02:00:00Z",cycle_at="2026-12-18T01:00:00Z"))
    def test_gap(self):
        with self.assertRaises(ValueError):
            hourly_flux(self.row(),self.row(valid_at="2026-12-18T03:00:00Z"))
    def test_statistic(self):
        with self.assertRaises(ValueError):
            hourly_flux(self.row(),self.row(valid_at="2026-12-18T02:00:00Z",statistic="mean"))
