"""Contrato de comparación del explorador. Sin red."""
import sys
import tempfile
import json
from datetime import datetime
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from urllib.error import URLError, HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pirineo_v2 as v2


class Compare(unittest.TestCase):
    def test_transient_error_and_quota(self):
        client = v2.pirineo.pd
        reply = MagicMock()
        reply.__enter__.return_value.read.return_value = b'{"ok":true}'
        url = "https://example.org/forecast"
        with patch.object(client.time, "sleep"), patch.object(client.urllib.request, "urlopen") as request:
            request.side_effect = [URLError("timeout"), reply]
            self.assertTrue(v2.fetch(url)["ok"])
            self.assertEqual(request.call_count, 2)
            request.reset_mock()
            request.side_effect = HTTPError(url, 429, "quota", {}, None)
            with self.assertRaises(RuntimeError):
                v2.fetch(url)
            self.assertEqual(request.call_count, 1)

    def test_exact_coordinates_and_incomplete_snow(self):
        points = [{"id": "test", "lat": 42.7986, "lon": 1.9155, "alt_dem": 1205, "alt_ref": 1219}]

        def get(url):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual(q["elevation"], ["1205"])
            self.assertEqual(q["latitude"], ["42.7986"])
            self.assertEqual(q["timezone"], ["UTC"])
            return {"hourly": {"time": [f"2026-12-16T0{i}:00" for i in range(6)],
                               "temperature_2m": [1, 2, 3, 4, 5, 6], "snowfall": [0, 0, 0, 1, None, 2]}}

        for model in v2.MODELS:
            row = v2.compare(points, model, get)["test"]
            self.assertEqual(row["time"], ["2026-12-16T00:00", "2026-12-16T03:00"])
            self.assertEqual(row["m"][model]["snowfall"], [0, None])
            self.assertEqual(row["m"][model]["temperature_2m"], [1, 4])

    def test_partial_fields_and_utc_anchor(self):
        issues, stored = [], []
        start = datetime(2026, 12, 16, 23)

        def get(url):
            q = parse_qs(urlsplit(url).query)
            self.assertEqual(q["start_hour"], ["2026-12-16T23:00"])
            self.assertEqual(q["end_hour"], ["2026-12-17T00:00"])
            self.assertNotIn("forecast_hours", q)
            if "temperature_2m" in q["hourly"][0]:
                raise TimeoutError()
            times = ["2026-12-16T23:00", "2026-12-17T00:00"]
            if "pressure_msl" in q["hourly"][0]:
                times[1] = "2026-12-17T01:00"
            return [{"hourly": {"time": times, "temperature_850hPa": [0, 1]}}
                    for _ in q["latitude"][0].split(",")]

        data = v2.af.run(hours=2, get=get, start=start, sleep=lambda _: None,
                         on_block=lambda d: stored.append(set(d)),
                         on_error=lambda k, exc: issues.append((k, type(exc))))
        self.assertIn("perfiles", data)
        self.assertEqual(len(stored), 1)
        self.assertNotIn("sinoptica", data)
        self.assertNotIn("meso", data)
        self.assertEqual(issues, [("meso", TimeoutError), ("sinoptica", ValueError)])

    def test_backup_uses_hourly_rain_only_for_matching_cycle(self):
        from datetime import timedelta
        start = datetime(2026, 12, 16, 20)
        times = [(start + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(48)]
        rows = [{"elevation": 1600, "hourly": {"time": times, "precipitation": [1, 2, 3, 0, None, 1]+[0]*42,
                                              "temperature_2m": [0]*48, "wind_gusts_10m": [25]*48}} for _ in range(4)]
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            path = base / "grid.json"
            path.write_text('{"status":"error"}')
            args = (base, rows, [42.3, 42.38], [1.45, 1.53])
            with self.assertRaises(ValueError):
                v2.stage_route_backup(*args, start + timedelta(hours=1))
            self.assertEqual(json.loads(path.read_text()), {"status": "error"})
            self.assertTrue(v2.stage_route_backup(*args, start))
            g = json.loads(path.read_text())
            self.assertEqual(g["modelo"], "icon_eu")
            self.assertEqual(g["fields"]["precipitation"][0], [6]*4)
            self.assertEqual(g["fields"]["precipitation"][1], [None]*4)
            self.assertFalse(v2.stage_route_backup(*args, start))
            for row in rows:
                row["hourly"]["wind_gusts_10m"] = [None]*48
            path.write_text('{"status":"error"}')
            with self.assertRaises(ValueError):
                v2.stage_route_backup(*args, start)

    def test_front_has_support(self):
        af = v2.af
        axis = list(range(12))
        t = [[300 + (20 if i > 5 else 0) for i in axis] for _ in axis]
        t[4][5] = None
        _, _, mask = af.front_diagnostic(t, axis, axis)
        self.assertEqual(mask[4][5], 0)
        for j, row in enumerate(mask):
            for i, active in enumerate(row):
                if active:
                    self.assertGreater(sum(sum(r[i-1:i+2]) for r in mask[j-1:j+2]), 1)
