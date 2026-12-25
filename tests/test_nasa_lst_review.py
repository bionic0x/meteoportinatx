import copy
import importlib.util
import json
import os
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nasa_lst_review as n  # noqa: E402

DOC = json.loads(n.MANIFEST.read_bytes())
CLEAN, NEAR, CLOUD = 0b000000, 0b100001, 0b110010


def granule(day, wfj=-5., clear=12, cloudy=0):
    points = [{"id": f"C{i}", "lat": 42, "lon": 1, "alt": 2000, "air_c": 0., "kt": .8, "spread": .01} for i in range(clear)]
    points += [{"id": f"N{i}", "lat": 42, "lon": 1, "alt": 500, "air_c": 0., "kt": .2, "spread": .01} for i in range(cloudy)]
    return {"overpass_utc": day+"T12:00:00", "wfj_snow_c": wfj, "stations": points}


def sampled(near_error=0., near_shift=0., cloudy=0, near_wfj=4):
    stations = {f"C{i}": (["NEAR", 5.+near_shift] if i % 2 else ["CLEAN", 5.]) for i in range(12)}
    stations |= {f"N{i}": ["CLOUD", None] for i in range(cloudy)}
    wfj = [["CLEAN", -5.5]]*4+[["NEAR", -5.+near_error]]*near_wfj
    return {"stations": stations, "domains": {"weissfluhjoch": wfj, "masella": [["NEAR", 0.]]*6+[["CLOUD", None]]*2}}


class ReviewTests(unittest.TestCase):
    DAYS = ("2015-03-06", "2016-03-10", "2014-03-08")

    def run_case(self, days=DAYS, **kw):
        return n.analyse([granule(d, cloudy=kw.get("cloudy", 0)) for d in days], [sampled(**kw) for _ in days])

    def test_verdicts(self):
        self.assertEqual(self.run_case()["verdict"], "USABLE_WITH_DECLARED_RULE")
        self.assertEqual(self.run_case(near_error=4.)["verdict"], "NOT_USABLE")
        self.assertEqual(self.run_case(near_shift=-3.)["checks"], {"wfj_median": True, "wfj_mae": True, "stations_shift": False})
        self.assertEqual(self.run_case(days=self.DAYS[:2])["verdict"], "UNKNOWN")
        self.assertEqual(self.run_case(near_wfj=2)["verdict"], "UNKNOWN")

    def test_altitude_alone_does_not_look_like_a_cloud_effect(self):
        """Dudosas arriba y frías, limpias abajo y cálidas: sin parejas a igual altitud no hay desplazamiento."""
        def value(alt):
            return 7-9*alt/2000
        near, clean = [(a, value(a)) for a in range(1500, 2400, 100)], [(a, value(a)) for a in range(100, 1700, 100)]
        pairs = n.matched(near, clean)
        self.assertEqual(len(pairs), 5)  # de 1500 a 1900 m; más arriba no hay limpias
        self.assertLess(max(map(abs, pairs)), 2)
        self.assertEqual(n.matched([(2300, -3.)], [(500, 5.)]), [])

    def test_ground_readings_are_not_stored_and_must_match(self):
        self.assertFalse(any("stations" in g for g in DOC["granules"]))
        self.assertNotIn("air_c", n.MANIFEST.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "ground readings differ"):
            n.with_stations(DOC["granules"][:1], lambda resource, query: [])

    def test_mask_table_and_coverage(self):
        out = self.run_case(cloudy=7)
        self.assertEqual(out["cloud_mask"], {"clear_high": {"CLEAN": 18, "NEAR": 18}, "cloudy_low": {"CLOUD": 21}})
        cover = out["coverage"]["2015-03-06"]
        self.assertEqual((cover["strict"]["stations_covered"], cover["with_near"]["stations_covered"]), (0, 1))
        self.assertAlmostEqual(cover["with_near"]["stations_mean_fraction"], .75)

    def test_classes(self):
        self.assertEqual([n.klass(q, 270.) for q in (CLEAN, NEAR, CLOUD, NEAR | 0b0100, 0b010000)], ["CLEAN", "NEAR", "CLOUD", "OTHER", "OTHER"])
        self.assertEqual((n.klass(CLEAN, None), n.klass(NEAR, None)), ("OTHER", "OTHER"))

    def test_solar_geometry(self):
        # Equinoccio, mediodía solar en 42 N: coseno del cenit = cos(42).
        self.assertAlmostEqual(n.solar_cosine(datetime(2015, 3, 20, 12, 8), 42, 0), .743, delta=.01)
        self.assertLess(n.solar_cosine(datetime(2015, 3, 20, 0), 42, 0), 0)

    def test_station_points_need_valid_complete_readings(self):
        station = {"codi_estacio": "Z3", "latitud": "42.4", "longitud": "1.8", "altitud": "2229"}
        t = datetime(2015, 3, 6, 12, 51)
        rows = [{"codi_estacio": "Z3", "codi_variable": "36", "codi_base": "SH", "codi_estat": "V", "data_lectura": f"2015-03-06T{h}:00.000",
                 "valor_lectura": "800"} for h in ("12:00", "12:30", "13:00")]
        rows.append({**rows[1], "codi_variable": "32", "valor_lectura": "3.5"})
        point = n.station_points(rows, [station], t)[0]
        self.assertEqual((point["id"], point["air_c"]), ("Z3", 3.5))
        self.assertTrue(.7 < point["kt"] < 1.1)
        for i in range(4):
            self.assertEqual(n.station_points(rows[:i]+[{**rows[i], "codi_estat": "T"}]+rows[i+1:], [station], t), [])

    def test_manifest_is_frozen_and_pins_the_archived_originals(self):
        self.assertEqual(DOC["protocol"], n.PROTOCOL)
        self.assertEqual(len({g["sha256"] for g in DOC["granules"]}), 8)
        known = {}
        for m in ("20261224", "20261225"):
            doc = json.loads((n.MANIFEST.parent/f"nasa-surface-pilot-{m}.json").read_bytes())
            rows = doc["selection"]["dates"]
            for r in rows if isinstance(rows, list) else rows["LST"]:
                known[r["granules"]["VNP21"]["granule_id"]] = (doc["selection_sha256"], r["granules"]["VNP21"]["name"])
        self.assertEqual({g["granule_id"]: (g["selection_sha256"], g["name"]) for g in DOC["granules"]}, known)
        changed = copy.deepcopy(DOC)
        changed["protocol"]["min_pairs_per_date"] = 1
        with self.assertRaises(ValueError):
            n.review(changed, None)
        with mock.patch.object(n, "with_stations", lambda g, get: g), self.assertRaisesRegex(ValueError, "original differs"):
            n.review(DOC, lambda path: b"other", None)

    def test_only_the_trusted_context_without_nasa_credential(self):
        with mock.patch.object(sys, "argv", ["x"]), mock.patch.dict(os.environ, {}, clear=True), self.assertRaises(PermissionError):
            n.main()
        text = (n.pilot.ROOT/".github/workflows/nasa-lst-review.yml").read_text(encoding="utf-8")
        self.assertNotIn("EARTHDATA", text)
        self.assertNotIn("secrets.", text.split("  review:")[0])
        self.assertIn("github.event_name == 'push'", text.split("  review:")[1])
        # Los dos puntos y espacio de «:all: » en una sola línea dejan el archivo sin validez y GitHub no lo ejecuta.
        for line in text.splitlines():
            self.assertFalse(re.match(r"\s*- run: [^|].*: ", line), line)
        for use in re.findall(r"uses: (\S+)", text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")

    @unittest.skipIf(any(importlib.util.find_spec(x) is None for x in ("numpy", "h5py")), "numpy y h5py en su workflow")
    def test_real_format_sampling(self):
        import h5py
        import numpy as np
        lat, lon = np.meshgrid(np.linspace(42.5, 42.4, 12), np.linspace(1.7, 1.85, 12), indexing="ij")
        lst, qc = np.full((12, 12), 13500, "u2"), np.full((12, 12), CLEAN, "u2")
        qc[:, 6:] = NEAR
        lst[0, 0], qc[0, 0] = 0, CLOUD
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"x.nc"
            with h5py.File(path, "w") as f:
                for k, v in {"g/LST": lst, "g/QC": qc, "geo/latitude": lat, "geo/longitude": lon}.items():
                    f[k] = v
            layers = n.read_layers(path)
        points = [{"id": "A", "lat": float(lat[3, 2]), "lon": float(lon[3, 2])}, {"id": "B", "lat": float(lat[3, 9]), "lon": float(lon[3, 9])},
                  {"id": "FAR", "lat": 41., "lon": 1.}]
        out = n.sample(layers, points, {"d": {"center": [42.45, 1.775], "radius_m": 30000}})
        self.assertEqual(out["stations"], {"A": ["CLEAN", -3.15], "B": ["NEAR", -3.15]})
        self.assertEqual((len(out["domains"]["d"]), out["domains"]["d"][0]), (144, ["CLOUD", None]))


if __name__ == "__main__":
    unittest.main()
