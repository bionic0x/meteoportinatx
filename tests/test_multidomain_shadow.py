import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import arome_wcs_geo05_partial_replay as partial
import multidomain_territory_shadow as territory

class ShadowTests(unittest.TestCase):
    def test_missing_field_not_zero(self):
        coords = [(42.5, 1.8)]
        field = {"coords": coords, "values": [270.0], "step": 0.1}
        f = {("001", "tw2", partial.native.CYCLE, 5): field}
        r = partial.sample(f, coords, 0, {"lat": 42.5, "lon": 1.8, "z_m": 2000},
                           "A", "001", partial.native.CYCLE, 5, 1900)
        self.assertIsNone(r["t_c"])
        self.assertEqual(r["qc"]["state"], "UNKNOWN")
        self.assertIsNone(r["wind_ms"])
    def test_reject_cell_mismatch(self):
        f = {("001", "t2", partial.native.CYCLE, 5): {"coords": [(42.6, 1.8)], "values": [270.0], "step": 0.1}}
        with self.assertRaises(ValueError):
            partial.sample(f, [(42.5, 1.8)], 0, {}, "A", "001", partial.native.CYCLE, 5, 1900)
    def test_exact_roster(self):
        self.assertEqual(len(partial.EXPECTED), 33)
        self.assertEqual(len(partial.MISSING), 2)
        self.assertTrue(partial.MISSING <= partial.EXPECTED)
    def test_original_inventory_not_changed(self):
        self.assertEqual(territory.AX[0], 17107559785)
        self.assertTrue(all(territory.in_bbox(p, territory.PILOT) for p in territory.REFERENCE.values()))
        self.assertFalse(territory.in_bbox((1.0, 42.5), territory.PILOT))
    def test_era_missing_support_rejected(self):
        with self.assertRaises(ValueError):
            territory.era_report({}, {})
    def test_no_hidden_provider_calls(self):
        with patch.object(partial, "download_original", return_value=b"not a zip"):
            with self.assertRaises(ValueError):
                partial.capture(partial.PARENT, partial.EXPECTED)

if __name__ == "__main__":
    unittest.main()
