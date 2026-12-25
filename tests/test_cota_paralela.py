"""Cota de nieve en paralelo: se publica aislada, no altera nada de lo que ya se publica y sabe decir que no sabe."""
import gzip
import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
import cota_paralela_compara as compara  # noqa: E402
import pirineo  # noqa: E402

DEM = {"lat_n": 42.5, "lon_w": 1.9, "step": .1, "nlat": 1, "nlon": 1, "rows": [[1600]], "_tiles": {"stub": True}}


def column(surface, t2=3.0, hours=4, rain=1.0, wind=False):
    times = [f"2026-12-28T{h:02d}:00" for h in range(hours)]
    out = {"time": times, "_elevation": surface, "temperature_2m": [t2] * hours, "dew_point_2m": [t2 - 1] * hours,
           "surface_pressure": [1013.25 * (1 - 2.25577e-5 * (surface or 0)) ** 5.25588] * hours, "precipitation": [rain] * hours}
    for p, z in ((925, 780), (850, 1480), (700, 3010), (600, 4200), (500, 5570)):
        out.update({f"temperature_{p}hPa": [t2 - .0065 * (z - (surface or 0))] * hours, f"relative_humidity_{p}hPa": [95] * hours,
                    f"geopotential_height_{p}hPa": [z] * hours})
        if wind:
            out.update({f"wind_speed_{p}hPa": [20.0] * hours, f"wind_direction_{p}hPa": [300.0] * hours})
    return out


class Request(unittest.TestCase):
    def test_one_request_real_surface_and_no_retries(self):
        answers = [{"elevation": 1000 + i, "hourly": {"time": ["2026-12-28T00:00"]}} for i in range(4)]
        with patch.object(pirineo.pd, "get_json", return_value=answers) as get:
            raw = pirineo.src_profile_parallel()
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.kwargs, {"timeout": 30, "retries": 0})
        query = urllib.parse.parse_qs(urllib.parse.urlparse(get.call_args.args[0]).query)
        self.assertEqual(query["elevation"], ["nan,nan,nan,nan"])
        self.assertEqual((query["latitude"], query["longitude"]), (["42.70,42.40,42.80,42.50"], ["1.80,1.90,0.70,1.20"]))
        self.assertEqual(len(query["hourly"][0].split(",")), 19)
        self.assertEqual({k: v["_elevation"] for k, v in raw.items()}, {"norte": 1000, "sur": 1001, "aran": 1002, "pallars": 1003})
        with patch.object(pirineo.pd, "get_json", return_value=answers[:3]), self.assertRaises(ValueError):
            pirineo.src_profile_parallel()

    def test_matches_the_study_nodes(self):
        import cota_malla_estudio as study
        self.assertEqual({k: pirineo.PARALLEL_POINTS[k] for k in study.MOVED}, study.MOVED)


class Block(unittest.TestCase):
    def test_same_physics_as_the_published_profile(self):
        block = pirineo.parallel_levels({"norte": column(1352)}, "ok", 0)["columnas"]["norte"]
        reference = pirineo.profile_diag(column(1352, wind=True))
        self.assertEqual((block["superficie_m"], block["horas"], block["desde"]), (1352, 4, "2026-12-28T00:00"))
        for field in pirineo.PARALLEL_FIELDS:
            self.assertEqual(block[field], [h[field] for h in reference], field)
        self.assertEqual(block["cota_estado"], ["OK"] * 4)

    def test_missing_surface_or_hours_is_unknown_never_a_level(self):
        gap = column(1352)
        gap["time"][2] = "2026-12-28T09:00"
        nan = {**column(1352), "_elevation": float("nan")}
        block = pirineo.parallel_levels({"norte": {**column(1352), "_elevation": None}, "aran": nan, "pallars": gap, "sur": {"_elevation": 1320}}, "ok", 0)
        self.assertEqual(block["estado"], "UNKNOWN")
        for name, value in block["columnas"].items():
            self.assertEqual(value["estado"], "UNKNOWN", name)
            self.assertNotIn("cota_copo_m", value)
        json.dumps(block, allow_nan=False)
        self.assertEqual(pirineo.parallel_levels(None, "error: X")["estado"], "UNKNOWN")


class Isolation(unittest.TestCase):
    def core(self, parallel):
        """`parallel`: lo que responde la fuente nueva, o una excepción."""
        order = []

        def stub(name, ttl, fn, **kw):
            order.append(name)
            if name == "perfil":
                return {k: column(1100, wind=True) for k in pirineo.PROFILE_POINTS}, "ok"
            if name == "perfil_paralelo":
                pirineo.SOURCE_AGE_MIN[name] = 7
                if isinstance(parallel, Exception):
                    raise parallel
                return parallel, "ok"
            raise RuntimeError("offline")
        poi = {"id": "les_angles", "nombre": "Les Angles", "lat": 42.5772, "lon": 2.0747, "tipo": "estacion", "zona": "Capcir", "alt_ref": 1600, "alt_dem": 1653}
        with TemporaryDirectory() as home, patch.object(pirineo, "HOME", Path(home)), patch.object(pirineo, "resolve_pois", return_value=[poi]), \
                patch.object(pirineo, "_cached", side_effect=stub), patch.object(pirineo, "src_points_metno", side_effect=RuntimeError("offline")), \
                patch.object(pirineo, "src_meteoclimatic", return_value=[]), patch.object(pirineo, "src_metar", return_value=[]), \
                patch.object(pirineo, "src_warnings", return_value=[]):
            return pirineo.build(dem=DEM)["core"], order

    def test_nothing_else_changes_whether_it_works_or_fails(self):
        works, order = self.core({k: column(1200, t2=-9.0) for k in pirineo.PARALLEL_POINTS})
        fails, _ = self.core(TimeoutError("cuota"))
        self.assertLess(order.index("perfil"), order.index("perfil_paralelo"))
        self.assertEqual(works["cota_paralela"]["estado"], "EXPERIMENTAL")
        self.assertEqual((fails["cota_paralela"]["estado"], fails["cota_paralela"]["fuente"]), ("UNKNOWN", "error: TimeoutError"))
        self.assertEqual(works["cota_paralela"]["edad_min"], 7)
        for core in (works, fails):
            self.assertNotIn("perfil_paralelo", core["fuentes"])
            self.assertNotIn("perfil_paralelo", core["fuentes_edad_min"])
            core.pop("cota_paralela")
            core.pop("issued")
        self.assertEqual(json.dumps(works, sort_keys=True, default=str), json.dumps(fails, sort_keys=True, default=str))

    def test_no_public_screen_reads_it(self):
        users = [p.name for p in (ROOT / "src").rglob("*") if p.suffix in (".py", ".html", ".js") and "cota_paralela" in p.read_text(encoding="utf-8")]
        self.assertEqual(users, ["pirineo.py"])


class Compare(unittest.TestCase):
    def cycle(self, issued, high, low, south_real=1320):
        rows = lambda surface: pirineo.profile_diag(column(surface, t2=3 - .0065 * (surface - 1352), wind=True))   # el mismo aire en todas
        return {"issued": issued, "pois": [{"id": "les_angles", "alt_dem": 1653}, {"id": "masella", "alt_dem": 1620}],
                "perfil": {"norte": rows(high), "sur": rows(1100), "aran": rows(high), "pallars": rows(high)},
                "cota_paralela": pirineo.parallel_levels({"norte": column(low), "aran": column(low), "pallars": column(low), "sur": column(south_real, t2=3 - .0065 * (south_real - 1352))}, "ok", 0)}

    def test_counts_what_each_level_allows_to_say(self):
        report = compara.compare([self.cycle("2026-12-28T00:05:00+00:00", 2282, 1352, south_real=2282)])
        self.assertEqual(report["afirmables"]["horas"], 8)
        angles, masella = report["por_punto"]["les_angles"], report["por_punto"]["masella"]
        self.assertEqual((angles["hoy"], angles["nueva"]), (0, 4))              # hoy queda por debajo de su columna
        self.assertEqual((masella["hoy"], masella["nueva"]), (4, 4))            # el sur no se toca, aunque su columna real no alcance
        self.assertEqual(sum(report["cambios"].values()), 8)
        self.assertEqual(report["por_plazo"]["0-24 h"]["horas"], 8)

    def test_loads_archives_once_and_reports_what_it_skips(self):
        good = self.cycle("2026-12-28T00:05:00+00:00", 2282, 1352)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("a", "b", "viejo", "portinatx"):
                (root / name).mkdir()
            (root / "a/core.json").write_text(json.dumps(good), encoding="utf-8")
            (root / "b/core.json.gz").write_bytes(gzip.compress(json.dumps(good).encode()))
            (root / "viejo/core.json").write_text(json.dumps({k: v for k, v in good.items() if k != "cota_paralela"}), encoding="utf-8")
            (root / "portinatx/core.json").write_text("{}", encoding="utf-8")
            cycles, skipped = compara.load([root])
        self.assertEqual((len(cycles), skipped), (1, {"sin_cota_paralela": 1, "otro_dominio": 1}))
        self.assertEqual(compara.compare([])["ciclos"], 0)

    def test_an_unavailable_new_column_is_not_calm_nor_rain(self):
        cycle = self.cycle("2026-12-28T00:05:00+00:00", 1100, 1352)
        cycle["cota_paralela"]["columnas"]["norte"] = {"estado": "UNKNOWN"}
        report = compara.compare([cycle])
        self.assertEqual(report["por_punto"]["les_angles"]["nueva"], 0)
        self.assertTrue(all(k.endswith("no se sabe") or "→ " + k.split(" → ")[0] in k for k in report["cambios"]))


if __name__ == "__main__":
    unittest.main()
