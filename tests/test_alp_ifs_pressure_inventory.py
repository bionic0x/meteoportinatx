"""Index inventory tests: no provider calls or fabricated profile values."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_ifs_pressure_inventory import inventory, PARAMS


def rows():
    return [{"date": "20261218", "time": "0600", "stream": "oper",
             "type": "fc", "step": "9", "levtype": "pl",
             "param": p, "levelist": str(n)} for p in PARAMS for n in (700, 850, 925)]


def raw(records):
    return "\n".join(json.dumps(r) for r in records).encode()


class NativePressureInventory(unittest.TestCase):
    def test_absence_is_not_interpolated(self):
        result = inventory(raw(rows()), 9)
        self.assertEqual(result["joint_levels_hpa"], [700, 850, 925])
        self.assertEqual(result["target_availability"]["800"], "NOT_IN_ALL_REQUIRED_FIELDS")
        self.assertIn(750, result["target_absent_from_all"])
        self.assertFalse(result["field_values_verified"])

    def test_single_param_is_not_complete(self):
        r = rows()
        r.append(dict(r[0], levelist="800"))
        result = inventory(raw(r), 9)
        self.assertNotIn(800, result["joint_levels_hpa"])
        self.assertNotIn(800, result["target_absent_from_all"])

    def test_duplicate_and_wrong_cycle_rejected(self):
        r = rows()
        with self.assertRaises(ValueError):
            inventory(raw(r + [r[0]]), 9)
        r[0]["time"] = "1200"
        with self.assertRaises(ValueError):
            inventory(raw(r), 9)


if __name__ == "__main__":
    unittest.main()
