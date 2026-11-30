"""NWP-08: funciones puras del conector DWD (sin red ni eccodes)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import dwd_icon_eu_eps as dwd  # noqa: E402


class Pure(unittest.TestCase):
    def test_urls(self):
        self.assertEqual(dwd.url("qv", "2026113012", 24),
                         "https://opendata.dwd.de/weather/nwp/icon-eu-eps/grib/12/qv/"
                         "icon-eu-eps_europe_icosahedral_model-level_2026113012_024_74_qv.grib2.bz2")
        self.assertTrue(dwd.url("clat", "2026113000").endswith("time-invariant_2026113000_clat.grib2.bz2"))

    def test_dewpoint_from_q(self):
        # q = 3,8 g/kg a 850 hPa: e ≈ 5,17 hPa → Td ≈ −2,3 °C (Magnus sobre agua)
        self.assertAlmostEqual(dwd.dewpoint_from_q(0.0038, 85000), -2.3, delta=0.1)
        self.assertIsNone(dwd.dewpoint_from_q(0, 85000))
        self.assertIsNone(dwd.dewpoint_from_q(None, 85000))

    def test_nearest_cells_pure_python(self):
        lats, lons = [42.0, 42.5, 43.0], [1.5, 1.9, 2.3]
        r = dwd.nearest_cells(lats, lons, [{"id": "a", "lat": 42.45, "lon": 1.88}])
        self.assertEqual(r["a"][0], 1)
        self.assertLess(r["a"][1], 6)

    def test_point_record_clips_supersaturation_and_flags_it(self):
        r = dwd.point_record(273.15, 85000, 0.02, 1546.0, 3.4, 1600)
        self.assertEqual(r["td_c"], r["t_c"])
        self.assertTrue(r["td_recortada_a_t"])
        r2 = dwd.point_record(273.15, 85000, 0.002, 1546.0, 3.4, 1600)
        self.assertFalse(r2["td_recortada_a_t"])
        self.assertLess(r2["tw_c"], r2["t_c"])
        self.assertEqual((r2["cota_modelo_m"], r2["cota_pedida_m"]), (1546, 1600))
        self.assertIsNone(dwd.point_record(None, 85000, 0.002, None, 1, 1600)["tw_c"])


if __name__ == "__main__":
    unittest.main()
