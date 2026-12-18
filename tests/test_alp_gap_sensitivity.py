import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from alp_gap_sensitivity import evaluate, replay
from alp_microclimate import interpolate


class GapSensitivityTests(unittest.TestCase):
    def row(self):
        return {"elevation": 1201, "utc_offset_seconds": 0,
                "hourly": {"time": ["2026-12-18T15:00"],
                           "temperature_850hPa": [-2], "relative_humidity_850hPa": [80],
                           "geopotential_height_850hPa": [1397],
                           "temperature_700hPa": [-12], "relative_humidity_700hPa": [80],
                           "geopotential_height_700hPa": [2938]},
                "hourly_units": {"temperature_850hPa": "°C", "relative_humidity_850hPa": "%",
                                 "geopotential_height_850hPa": "m",
                                 "temperature_700hPa": "°C", "relative_humidity_700hPa": "%",
                                 "geopotential_height_700hPa": "m"}}

    def test_gap_and_no_extrapolation(self):
        a = datetime(2026, 12, 18, 14, tzinfo=timezone.utc)
        d = evaluate(self.row(), "ecmwf_ifs025", a)["scenarios"]
        self.assertEqual(d["1500"]["known"], 0)
        self.assertEqual(d["1750"]["known"], 20)
        self.assertEqual(d["2000"]["known"], 20)
        pts = [(1397, -2, -3, 850, "850"), (2938, -12, -14, 700, "700")]
        self.assertIsNone(interpolate(pts, 1200, max_gap=2000))
        self.assertIsNone(interpolate(pts, 2000))
        with self.assertRaises(ValueError):
            interpolate(pts, 2000, max_gap=0)

    def test_frozen_hash_and_baseline(self):
        a = datetime(2026, 12, 18, 14, tzinfo=timezone.utc)
        raw = json.dumps(self.row()).encode()
        base = evaluate(self.row(), "ecmwf_ifs025", a)["scenarios"]["1500"]
        entry = {"response_sha256": hashlib.sha256(raw).hexdigest(),
                 "acquired_utc": a.isoformat(), "future_hours": 1,
                 "known_hours_by_altitude_m": {z: v["known"] for z, v in base["by_altitude_m"].items()}}
        receipt = {"schema": "alp-single-run-probe/2", "models": {"ecmwf_ifs025": {
            "status": "CAPTURED_UNATTESTED", "cycle_requested": "run", "cycle_after": "run",
            "points": {"masella": entry}}}}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "receipt.json").write_text(json.dumps(receipt))
            f = p / "ecmwf_ifs025-masella.json"
            f.write_bytes(raw)
            self.assertFalse(replay(p)["operational"])
            f.write_bytes(raw + b" ")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                replay(p)
            receipt["models"]["ecmwf_ifs025"]["status"] = "UNKNOWN"
            (p / "receipt.json").write_text(json.dumps(receipt))
            self.assertEqual(replay(p)["models"]["ecmwf_ifs025"]["points"]["masella"]["status"],
                             "UNKNOWN_SOURCE")
