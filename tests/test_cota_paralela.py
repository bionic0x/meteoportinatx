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

    def test_values_that_are_not_numbers_never_reach_the_json(self):
        dirty = column(1352)
        dirty["precipitation"] = [float("nan"), float("inf"), True, 1.0]
        dirty["temperature_850hPa"][1], dirty["dew_point_2m"][3] = float("nan"), "3"
        block = pirineo.parallel_levels({"norte": dirty}, "ok", 0)
        json.dumps(block, allow_nan=False)
        self.assertEqual(block["columnas"]["norte"]["pr_mm"], [None, None, None, 1.0])
        huge = {**column(300), "temperature_2m": [1e308] * 4}                     # finito, pero desborda al interpolar
        json.dumps(pirineo.parallel_levels({"norte": huge}, "ok", 0), allow_nan=False)

    def test_place_and_warm_layer_are_reported_as_they_are(self):
        frozen = column(1352, t2=-2.0)
        for p, t in ((850, 3.0), (700, -4.0), (600, -12.0), (500, -20.0)):         # aire bajo cero en el suelo y cálido encima
            frozen[f"temperature_{p}hPa"] = [t] * 4
        block = pirineo.parallel_levels({"norte": frozen, "aran": column(1243)}, "ok", 0)["columnas"]
        self.assertEqual([block[k]["capa_calida"] for k in ("norte", "aran")], [[True] * 4, [False] * 4])
        self.assertEqual((block["norte"]["lat"], block["norte"]["lon"]), pirineo.PARALLEL_POINTS["norte"])

    def test_missing_block_is_unknown(self):
        self.assertEqual(pirineo.parallel_levels(None, "error: X")["estado"], "UNKNOWN")


class Isolation(unittest.TestCase):
    def core(self, parallel):
        """`parallel`: lo que responde la fuente nueva, o una excepción."""
        order = []

        def stub(name, ttl, fn, **kw):
            order.append(name)
            if name == "perfil_paralelo":
                self.assertEqual((ttl, fn), (60, pirineo.src_profile_parallel))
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
        dirty, _ = self.core({k: {**column(1200), "precipitation": [float("nan")] * 4} for k in pirineo.PARALLEL_POINTS})
        json.dumps(dirty, allow_nan=False, default=str)
        for core in (works, fails):
            self.assertNotIn("perfil_paralelo", core["fuentes"])
            self.assertNotIn("perfil_paralelo", core["fuentes_edad_min"])
            core.pop("cota_paralela")
            core.pop("issued")
        self.assertEqual(json.dumps(works, sort_keys=True, default=str), json.dumps(fails, sort_keys=True, default=str))

    def test_no_public_screen_reads_it(self):
        users = [p.name for p in (ROOT / "src").rglob("*") if p.suffix in (".py", ".html", ".js") and "cota_paralela" in p.read_text(encoding="utf-8")]
        self.assertEqual(users, ["pirineo.py"])


def hour(when, copo, **extra):
    return {"t": when, "cota_copo_m": copo, "cota_cuajado_m": None if copo is None else copo + 200, "cota_estado": "OK", "cota_condicion": None,
            "capa_calida": False, "pr_mm": 1.0, **extra}


class Compare(unittest.TestCase):
    """Casos de una hora con resultado conocido: `hoy` y `nueva` dan la fila de cada perfil."""
    ISSUED, HOUR = "2026-12-28T00:05:00+00:00", "2026-12-28T06:00"
    ALTITUDES = {"les_angles": 1653, "masella": 1620, "envalira": 2411}

    def cycle(self, today, new, poi="les_angles", when=HOUR):
        """Una columna que no se da en `new` cuenta como caída."""
        fields = ("cota_copo_m", "cota_cuajado_m", "cota_estado", "cota_condicion", "capa_calida", "pr_mm")
        columns = {k: {"estado": "OK", "desde": when, "horas": 1, **{f: [v[f]] for f in fields}} for k, v in new.items()}
        return {"issued": self.ISSUED, "pois": [{"id": poi, "alt_dem": self.ALTITUDES[poi]}], "perfil": {k: [{**v, "t": when}] for k, v in today.items()},
                "cota_paralela": {"estado": "EXPERIMENTAL", "columnas": columns}}

    def change(self, today, new, poi="les_angles"):
        report = compara.compare([self.cycle(today, new, poi)])
        return next(iter(report["cambios"]), None), report["afirmables"]

    def test_each_phase_as_the_today_screen_would_say_it(self):
        h = lambda copo, **k: hour(self.HOUR, copo, **k)
        doubt, censored = {"cota_condicion": "GLACIACION_DUDOSA"}, {"cota_estado": "CENSURADA_SUPERFICIE"}
        for today, new, expected in ((h(1300), h(1600), "nieve → mezcla"), (h(1900), h(1300), "lluvia → nieve"), (h(1300), h(1900), "nieve → lluvia"),
                                     (h(2282, **censored), h(1900), "no se sabe → lluvia"), (h(1300), h(1300, **doubt), "nieve → no se sabe"),
                                     (h(None), h(1352, **censored), "no se sabe → nieve"), (h(1300), h(1300, cota_cuajado_m=None), "nieve → no se sabe")):
            with self.subTest(expected):
                found, totals = self.change({"norte": today}, {"norte": new})
                self.assertEqual(found, expected)
                self.assertEqual((totals["horas"], totals["hoy"], totals["nueva"]), (1, "no se sabe" not in expected.split(" → ")[0], "no se sabe" not in expected.split(" → ")[1]))

    def test_rain_in_either_column_counts_and_dry_hours_do_not(self):
        h = lambda rain: hour(self.HOUR, 1300, pr_mm=rain)
        for today, new, counted in ((0.0, 0.05, 0), (None, None, 0), (0.0, 0.1, 1), (0.1, 0.0, 1)):
            self.assertEqual(self.change({"norte": h(today)}, {"norte": h(new)})[1]["horas"], counted, (today, new))

    def test_the_south_keeps_todays_column(self):
        found, _ = self.change({"sur": hour(self.HOUR, 1300)}, {"sur": hour(self.HOUR, 2500)}, "masella")
        self.assertEqual(found, "nieve → nieve")

    def test_the_divide_needs_both_sides_and_takes_the_lowest(self):
        low, high = hour(self.HOUR, 1300), hour(self.HOUR, 3000)
        self.assertEqual(self.change({"norte": high, "sur": low}, {"norte": high}, "envalira")[0], "nieve → nieve")
        self.assertEqual(self.change({"norte": low, "sur": high}, {"norte": high}, "envalira")[0], "nieve → lluvia")
        found, totals = self.change({"norte": high, "sur": low}, {}, "envalira")
        self.assertEqual((found, totals["horas"], totals["sin_columna_nueva"]), (None, 0, 1))
        self.assertEqual(self.change({"sur": low}, {"norte": low}, "envalira")[0], "no se sabe → nieve")

    def test_a_missing_new_column_does_not_count_against_the_new_level(self):
        cycle = self.cycle({"norte": hour(self.HOUR, 1300)}, {})
        report = compara.compare([cycle])
        self.assertEqual((report["afirmables"], report["cambios"]), ({"horas": 0, "hoy": 0, "nueva": 0, "sin_columna_nueva": 1}, {}))

    def test_lead_time_and_warm_layer_lost_in_the_south(self):
        south = lambda warm: hour(self.HOUR, 1300, capa_calida=warm)
        cases = [(False, True), (True, True), (False, True)]
        cycles = [{**self.cycle({"sur": {**south(a), "capa_calida": {"base_m": 1} if a else None}}, {"sur": south(b)}, "masella"), "issued": f"2026-12-2{day}T00:05:00+00:00"} for day, (a, b) in zip((8, 7, 6), cases)]
        report = compara.compare(cycles)
        self.assertEqual(report["capa_calida_en_el_sur"], {"sur_como_se_publica": 1, "sur_con_superficie_real": 3, "solo_con_superficie_real": 2})
        self.assertEqual([v["horas"] for v in report["por_plazo"].values()], [1, 1, 1])

    def test_loads_archives_once_and_reports_what_it_skips(self):
        good = self.cycle({"norte": hour(self.HOUR, 1300)}, {"norte": hour(self.HOUR, 1300)})
        with TemporaryDirectory() as folder:
            root = Path(folder)
            broken = gzip.compress(json.dumps(good).encode())
            broken = broken[:12] + b"\xff" * 20 + broken[32:]
            texts = {"a": json.dumps(good), "viejo": json.dumps({k: v for k, v in good.items() if k != "cota_paralela"}),
                     "caida": json.dumps({**good, "cota_paralela": {"estado": "UNKNOWN"}}), "portinatx": "{}", "roto": "{"}
            for name, text in texts.items():
                (root / name).mkdir()
                (root / name / "core.json").write_text(text, encoding="utf-8")
            for name, data in (("b", gzip.compress(json.dumps(good).encode())), ("roto_gz", b"no es gzip"), ("roto_dentro", broken)):
                (root / name).mkdir()
                (root / name / "core.json.gz").write_bytes(data)
            cycles, skipped = compara.load([root])
        self.assertEqual((len(cycles), skipped), (1, {"anterior_a_la_cota_paralela": 1, "fuente_paralela_caida": 1, "otro_dominio": 1, "ilegible": 3}))
        self.assertEqual(compara.compare([])["ciclos"], 0)


if __name__ == "__main__":
    unittest.main()
