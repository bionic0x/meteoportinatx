"""A1.3a prospective-cut and metadata regressions, no network."""
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import nwp_station_probe as p  # noqa: E402

UTC = timezone.utc
RUN = datetime(2026, 12, 17, 0, tzinfo=UTC)
NOW = RUN + timedelta(hours=6)
S = {"lat": 42.5, "lon": 2.0, "alt_m": 1600}


def payload(elevation=1400, lon=2.0, labels=None, rr=None):
    times = labels or ["2026-12-17T06:00", "2026-12-17T07:00", "2026-12-17T08:00"]
    return json.dumps({"latitude": 42.5, "longitude": lon, "elevation": elevation, "utc_offset_seconds": 0,
                       "hourly_units": {"temperature_2m": "°C", "precipitation": "mm"},
                       "hourly": {"time": times, "temperature_2m": [-2, 0, 1], "precipitation": rr or [0, 1, 2]}}).encode()


class StationProbe(unittest.TestCase):
    def test_select_fixed_five_not_admitted(self):
        self.assertEqual(len(p.select_stations(ROOT)), 5)
        self.assertNotIn("mf-66067402", {s["station_id"] for s in p.select_stations(ROOT)})

    def test_explicit_run_and_elevation(self):
        t, a = p.run_from_metadata(json.dumps({"last_run_initialisation_time": RUN.timestamp()}).encode(), NOW)
        self.assertEqual(t, RUN)
        self.assertIsNone(a)
        for variant in p.VARIANTS:
            q = parse_qs(urlsplit(p.url_for("ecmwf_ifs025", S, t, variant)).query)
            self.assertEqual(q["run"], ["2026-12-17T00:00"])
            self.assertEqual(q["cell_selection"], ["nearest"])
            self.assertEqual(q["elevation"], ["nan" if variant == p.VARIANTS[0] else "1600"])
        with self.assertRaises(ValueError):
            p.run_from_metadata(b"{}", NOW)
        with self.assertRaises(ValueError):
            p.run_from_metadata(json.dumps({"last_run_initialisation_time": RUN.timestamp()}).encode(), NOW + timedelta(days=3))

    def test_future_windows_and_no_negative_precipitation(self):
        a = p.parse_response(payload(rr=[0, 1, -2]), S, RUN, p.VARIANTS[0])
        b = p.parse_response(payload(1600), S, RUN, p.VARIANTS[1])
        q, records = p.pair_summary(a, b, NOW, S)
        self.assertEqual(q["common_future_windows"], {"temperature_c": 2, "precipitation_mm": 0})
        self.assertEqual(len(records), 2)
        self.assertFalse(q["scoring_eligible"])
        self.assertEqual(q["provider_reported_delta_z_m"], 200)

    def test_different_cell_and_duplicate_rejected(self):
        a = p.parse_response(payload(), S, RUN, p.VARIANTS[0])
        b = p.parse_response(payload(1600, lon=2.01), S, RUN, p.VARIANTS[1])
        q, records = p.pair_summary(a, b, NOW, S)
        self.assertFalse(q["same_reported_cell"])
        self.assertEqual(records, [])
        with self.assertRaises(ValueError):
            p.parse_response(payload(labels=["2026-12-17T06:00"]*3), S, RUN, p.VARIANTS[0])
        with self.assertRaises(ValueError):
            p.parse_response(payload(1400), S, RUN, p.VARIANTS[1])

    def test_offline_capture_fails_closed(self):
        def fail(_):
            raise OSError("offline")
        r = p.capture(root=ROOT, get=fail, now=lambda: NOW)
        self.assertEqual(r["ledger_records"], 0)
        self.assertFalse(r["campaign_started"])
        self.assertTrue(all(m["status"] == "UNKNOWN" for m in r["models"].values()))


if __name__ == "__main__":
    unittest.main()
