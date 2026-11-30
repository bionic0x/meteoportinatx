"""ASI-01: campos 2D, diagnóstico frontal y perfiles (sin red)."""
import json
import sys
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import atmos_fields as af  # noqa: E402


class Physics(unittest.TestCase):
    def test_theta_e(self):
        te = af.theta_e(10.0, 80, 850)
        self.assertTrue(315 < te < 325, te)                      # aire templado y húmedo a 850 hPa
        self.assertGreater(af.theta_e(10.0, 90, 850), te)        # más húmedo → θe mayor
        self.assertGreater(af.theta_e(12.0, 80, 850), te)
        self.assertIsNone(af.theta_e(None, 80, 850))
        self.assertIsNone(af.theta_e(10.0, 0, 850))

    def test_front_mask_on_a_synthetic_boundary(self):
        lats, lons = af.axis(40, 45, 0.5), af.axis(-3, 5, 0.5)
        field = [[300 + (12 if lon > 1.0 else 0) + 0.1 * j for lon in lons] for j, _ in enumerate(lats)]
        mag, tfp, mask = af.front_diagnostic(field, lats, lons)
        cols = {i for row in mask for i, v in enumerate(row) if v}
        near = {i for i, lon in enumerate(lons) if 0.0 <= lon <= 2.0}
        self.assertTrue(cols and cols <= near, (cols, near))     # la zona frontal cae en el salto
        self.assertIsNone(mag[0][0])                             # bordes sin dato, no 0

    def test_gaps_stay_none(self):
        lats, lons = [0, 1, 2], [0, 1, 2]
        f = [[1, 1, 1], [1, None, 1], [1, 1, 1]]
        gx, gy = af.gradient(f, lats, lons)
        self.assertEqual(gx[1][1], 0.0)
        self.assertIsNone(af.gradient([[1, 1, 1], [None, 1, 1], [1, 1, 1]], lats, lons)[0][1][1])


class Run(unittest.TestCase):
    def test_end_to_end_with_fake_api(self):
        calls = []

        def get(url):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            calls.append(q)
            n = len(q["latitude"][0].split(","))
            variables = q["hourly"][0].split(",")
            times = [f"2026-12-01T{h:02d}:00" for h in range(7)]
            rows = []
            for k, lat in enumerate(q["latitude"][0].split(",")):
                h = {"time": times}
                for v in variables:
                    base = {"temperature_850hPa": 2.0 + float(q["longitude"][0].split(",")[k]),
                            "relative_humidity_850hPa": 70, "dew_point_2m": -4.0, "temperature_2m": -1.0}.get(v, 1.0)
                    h[v] = [None if v == "snowfall" else base] * len(times)
                rows.append({"elevation": 1800.0, "hourly": h})
            assert len(rows) == n
            return rows
        data = af.run(hours=7, get=get, sleep=lambda s: None)
        json.dumps(data)
        m = data["meso"]
        self.assertEqual(len(m["tiempos"]), 3)                   # cada 3 h
        self.assertEqual(len(m["campos"]["tw_2m"][0]), len(m["lats"]))
        self.assertLess(m["campos"]["tw_2m"][0][0][0], -1.0)     # Tw < T con Td < T
        self.assertIsNone(m["campos"]["snowfall"][0][0][0])      # ausente sigue ausente
        s = data["sinoptica"]
        self.assertIn("zona_frontal", s["campos"])
        p = data["perfiles"]
        self.assertEqual(len(p["puntos"]), 13)
        self.assertEqual(len(p["t_c"][0][0]), len(af.LEVELS))
        self.assertTrue(all(len(c["latitude"][0].split(",")) <= 100 for c in calls))


if __name__ == "__main__":
    unittest.main()
