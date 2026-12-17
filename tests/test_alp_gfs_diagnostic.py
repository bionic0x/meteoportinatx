import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_gfs_diagnostic import summarize


class DiagnosticTests(unittest.TestCase):
    def test_null_surface(self):
        raw = json.dumps({"hourly": {"temperature_2m": [None, None]},
                          "hourly_units": {"temperature_2m": "undefined"}})
        self.assertEqual(summarize(raw, ["temperature_2m"]),
                         {"temperature_2m": {"unit": "undefined", "length": 2, "finite": 0}})

    def test_partial_and_missing(self):
        raw = json.dumps({"hourly": {"temperature_2m": [0, None, -2, True]},
                          "hourly_units": {"temperature_2m": "°C"}})
        result = summarize(raw, ["temperature_2m", "surface_pressure"])
        self.assertEqual(result["temperature_2m"]["finite"], 2)
        self.assertEqual(result["surface_pressure"], {"unit": None, "length": 0, "finite": 0})

    def test_malformed_json(self):
        with self.assertRaises(ValueError):
            summarize(b"not json", ["temperature_2m"])


if __name__ == "__main__":
    unittest.main()
