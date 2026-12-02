"""F1: pista de perfiles verticales (niveles de presión, superficie real del modelo, sin reducción a cota)."""
import gzip
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cap", ROOT / "scripts/nwp_capture.py")
cap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cap)


def perfil_payload(url, hours=4, sin_niveles=False):
    q = parse_qs(urlparse(url).query)
    n = len(q["latitude"][0].split(","))
    rows = []
    for i in range(n):
        h = {"time": [f"2026-12-02T{k:02d}:00" for k in range(hours)],
             "temperature_2m": [-2.0] * hours, "dew_point_2m": [-6.0] * hours, "surface_pressure": [820.0] * hours}
        if not sin_niveles:
            for p in cap.PERFIL_NIVELES:
                h[f"temperature_{p}hPa"] = [1.0] * hours
                h[f"relative_humidity_{p}hPa"] = [40.0] * hours
                h[f"geopotential_height_{p}hPa"] = [float(1500 + (850 - p) * 12)] * hours
        rows.append({"latitude": 42.3, "longitude": 1.9, "elevation": 1600.0 + i, "hourly": h})
    return json.dumps(rows).encode()


class Perfiles(unittest.TestCase):
    def test_url_has_levels_and_no_elevation_reduction(self):
        pts = cap.perfil_points(cap.points())
        self.assertEqual(len(pts), len({(p["lat"], p["lon"]) for p in cap.points()}))
        q = parse_qs(urlparse(cap.build_url("ecmwf_ifs025", "perfil", pts, 10)).query)
        self.assertEqual(set(q["elevation"][0].split(",")), {"nan"})
        for v in ("temperature_850hPa", "geopotential_height_700hPa", "wind_direction_500hPa", "surface_pressure"):
            self.assertIn(v, q["hourly"][0])
        self.assertNotIn("ecmwf_ifs", [m for m in cap.TRACKS["perfiles"] if m != "ecmwf_ifs025"])

    def test_capture_writes_separate_track_with_model_surface(self):
        with tempfile.TemporaryDirectory() as d:
            res = cap.capture(Path(d), tracks=("perfiles",), fetch=perfil_payload, meta_fetch=lambda u: {})
            self.assertEqual({r["estado"] for r in res}, {"escrito"})
            self.assertTrue(all(r["ruta"].startswith("perfiles/") for r in res))
            rec = json.loads(gzip.decompress((Path(d) / res[0]["ruta"]).read_bytes()))
            self.assertEqual(rec["perfil"]["reduccion_a_cota"], "ninguna (elevation=nan)")
            self.assertEqual(list(rec["perfil"]["superficie_modelo_m"].values())[0], 1600.0)
            self.assertIn("temperature_850hPa", rec["variables_presentes"])
            self.assertEqual(cap.verify(Path(d))["integro"], True)

    def test_missing_levels_are_declared_absent_not_zero(self):
        with tempfile.TemporaryDirectory() as d:
            res = cap.capture(Path(d), tracks=("perfiles",), fetch=lambda u: perfil_payload(u, sin_niveles=True),
                              meta_fetch=lambda u: {})
            rec = json.loads(gzip.decompress((Path(d) / res[0]["ruta"]).read_bytes()))
            self.assertIn("temperature_850hPa", rec["variables_ausentes"])


class Reintentos(unittest.TestCase):
    def test_read_timeout_is_retried(self):
        calls = []

        class R:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b"{}"

        def opener(req, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise TimeoutError("The read operation timed out")
            return R()

        self.assertEqual(cap._get_bytes("http://x", sleep=lambda s: None, opener=opener), b"{}")
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
