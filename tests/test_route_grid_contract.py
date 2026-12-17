"""Contrato entre la rejilla que publica Python y el motor de ruta (JS). Sin red.

Open-Meteo simulado para la aritmética exacta; fixtures reales de `tests/fixtures/` (ver su README) para la rejilla
publicada y para la respuesta 429 de cuota agotada (issue #32).
"""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pirineo  # noqa: E402

LATS = [round(42.30 + 0.05 * i, 2) for i in range(8)]
LONS = [round(1.45 + 0.05 * j, 2) for j in range(16)]
WEST = [round(0.45 + 0.05 * j, 2) for j in range(20)]          # bloque opcional del oeste (17/12/2026)
NORTH = [42.70, 42.75, 42.80]


def is_west(url):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    return q["longitude"][0].split(",")[0] == "0.45"
N_HOURS = 48
FIXTURES = ROOT / "tests" / "fixtures"
REAL_GRID = FIXTURES / "pirineo_grid_real_20261208.json"
REAL_429 = FIXTURES / "open_meteo_429_20261208.json"
ENGINE = json.dumps(str(ROOT / "src" / "route_engine.js"))
TRY_CREATE = "try { E.createGrid(JSON.parse(require('fs').readFileSync(0,'utf8'))); console.log('{\"ok\":true}'); }" \
             " catch (e) { console.log(JSON.stringify({ok:false,msg:e.message})); }"


def fake_open_meteo(url, timeout=60, start=datetime(2026, 11, 11, tzinfo=timezone.utc)):
    """Una respuesta por celda (lat-mayor, como la consulta), con campos analíticos para poder comprobar el resultado."""
    cells = []
    t = [(start + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(N_HOURS)]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    coords = zip(map(float, q["latitude"][0].split(",")), map(float, q["longitude"][0].split(",")))
    for la, lo in coords:
        hourly = {"time": t}
        hourly["temperature_2m"] = [5 + 10 * (la - 42.30) + 0.1 * h for h in range(N_HOURS)]
        hourly["dew_point_2m"] = [x - 2 for x in hourly["temperature_2m"]]
        hourly["precipitation"] = [1.0 if 3 <= h < 6 else 0.0 for h in range(N_HOURS)]      # 3 mm en el bloque k=3
        hourly["snowfall"] = [0.0] * N_HOURS
        hourly["wind_speed_10m"] = [20.0] * N_HOURS
        hourly["wind_gusts_10m"] = [30.0 + h for h in range(N_HOURS)]
        hourly["freezing_level_height"] = [2400.0] * N_HOURS
        cells.append({"elevation": 1500.0 + 100 * (lo - 1.45), "hourly": hourly})
    return cells


class GridPublishing(unittest.TestCase):
    def grid(self):
        with patch.object(pirineo.pd, "get_json", side_effect=fake_open_meteo):
            return pirineo.src_grid_om()

    def test_shape_and_new_fields(self):
        g = self.grid()
        self.assertEqual(g["paso_h"], 3)
        self.assertEqual(len(g["time"]), 16)
        for v in ("temperature_2m", "dew_point_2m", "wind_speed_10m", "wind_gusts_10m", "precipitation", "freezing_level_height"):
            self.assertEqual(len(g["fields"][v]), 16, v)
            self.assertTrue(all(len(r) == 11 * 36 for r in g["fields"][v]), v)
        self.assertEqual(len(g["elev"]), 11 * 36)
        self.assertIn("(t_k-1 h, t_k+2 h]", g["acumulado"]["semantica"])
        json.dumps(g, allow_nan=False)

    def test_north_extent_and_order(self):
        g = self.grid()
        self.assertEqual(g["lats"], LATS + NORTH)
        self.assertEqual(g["lons"], WEST + LONS)                 # eje uniforme y creciente: 0,45 … 2,20
        self.assertAlmostEqual(g["fields"]["temperature_2m"][0][-1], 10.0)
        self.assertAlmostEqual(g["fields"]["temperature_2m"][0][4 * 36 + 20], 7.0)     # 42,50 N 1,45 E
        self.assertAlmostEqual(g["elev"][0], 1500.0 + 100 * (0.45 - 1.45))            # celda del oeste en su sitio
        self.assertAlmostEqual(g["elev"][20], 1500.0)
        self.assertNotIn("oeste", g)

    def test_north_failure_preserves_original_footprint(self):
        def get(url, timeout):
            if "42.70" in url:
                raise TimeoutError()
            return fake_open_meteo(url)

        with patch.object(pirineo.pd, "get_json", side_effect=get):
            g = pirineo.src_grid_om()
        self.assertEqual((g["lats"], g["lons"]), (LATS, WEST + LONS))
        self.assertEqual(len(g["elev"]), 8 * 36)
        self.assertIn("sin cobertura", g["norte"])
        self.assertTrue(all(len(row) == 8 * 36 for field in g["fields"].values() for row in field))

    def test_west_failure_preserves_previous_grid(self):
        def get(url, timeout):
            if is_west(url):
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, io.BytesIO(b"{}"))
            return fake_open_meteo(url)

        with patch.object(pirineo.pd, "get_json", side_effect=get):
            g = pirineo.src_grid_om()
        self.assertEqual((g["lats"], g["lons"]), (LATS + NORTH, LONS))
        self.assertEqual(len(g["elev"]), 176)
        self.assertIn("sin cobertura", g["oeste"])
        self.assertTrue(all(len(row) == 176 for field in g["fields"].values() for row in field))

    def test_north_and_west_failure_keep_the_historical_128_cells(self):
        def get(url, timeout):
            if is_west(url) or "42.70" in url:
                raise TimeoutError()
            return fake_open_meteo(url)

        with patch.object(pirineo.pd, "get_json", side_effect=get):
            g = pirineo.src_grid_om()
        self.assertEqual((g["lats"], g["lons"], len(g["elev"])), (LATS, LONS, 128))
        self.assertIn("norte", g)
        self.assertIn("oeste", g)

    def test_discontinuous_time_and_missing_precipitation(self):
        cells = fake_open_meteo("?latitude=42.30&longitude=1.45")
        h = cells[0]["hourly"]
        h["precipitation"][4] = None
        self.assertIsNone(pirineo.route_grid(cells, [42.3], [1.45], "test")["fields"]["precipitation"][1][0])
        h["time"][4] = h["time"][3]
        with self.assertRaisesRegex(ValueError, "consecutivas"):
            pirineo.route_grid(cells, [42.3], [1.45], "test")

    def test_three_hour_sums_and_instants(self):
        g = self.grid()
        self.assertEqual(g["fields"]["precipitation"][1][0], 3.0)       # horas 3,4,5
        self.assertEqual(g["fields"]["precipitation"][0][0], 0.0)
        self.assertEqual(g["fields"]["wind_gusts_10m"][2][5], 36.0)     # instantáneo en h=6, sin suma

    def test_wrong_cell_count_fails_closed(self):
        with patch.object(pirineo.pd, "get_json", side_effect=lambda *a, **k: fake_open_meteo(*a)[:-1]):
            with self.assertRaisesRegex(ValueError, "64"):
                pirineo.src_grid_om()

    def test_missing_optional_series_remains_unknown(self):
        cells = fake_open_meteo("?latitude=42.30&longitude=1.45")
        for cell in cells:
            del cell["hourly"]["freezing_level_height"]
            cell["hourly"]["snowfall"] = []
        grid = pirineo.route_grid(cells, [42.3], [1.45], "test")
        for key in ("freezing_level_height", "snowfall"):
            self.assertTrue(all(x is None for row in grid["fields"][key] for x in row))
        self.assertEqual(grid["fields"]["temperature_2m"][0][0], 5.0)

    def test_bad_values_and_incomplete_sum_remain_unknown(self):
        cells = fake_open_meteo("?latitude=42.30&longitude=1.45")
        cells[0]["hourly"]["precipitation"][4] = -1
        cells[0]["hourly"]["temperature_2m"][0] = float("nan")
        cells[0]["hourly"]["snowfall"] = [0.0, 0.0]
        grid = pirineo.route_grid(cells, [42.3], [1.45], "test")
        self.assertIsNone(grid["fields"]["precipitation"][1][0])
        self.assertIsNone(grid["fields"]["temperature_2m"][0][0])
        self.assertIsNone(grid["fields"]["snowfall"][0][0])
        json.dumps(grid, allow_nan=False)

    def test_incomplete_or_discontinuous_time_axis_fails(self):
        for kind in ("short", "duplicate"):
            cells = fake_open_meteo("?latitude=42.30&longitude=1.45")
            axis = cells[0]["hourly"]["time"]
            if kind == "short":
                axis.pop()
            else:
                axis[3] = axis[2]
            with self.assertRaisesRegex(ValueError, "48 horas|no consecutivas"):
                pirineo.route_grid(cells, [42.3], [1.45], "test")

    @unittest.skipUnless(shutil.which("node"), "Node requerido")
    def test_published_grid_is_consumable_by_route_engine(self):
        g = self.grid()
        script = f"""
const E=require({json.dumps(str(ROOT / 'src' / 'route_engine.js'))});
const G=E.createGrid(JSON.parse(require('fs').readFileSync(0,'utf8')));
const T0=Date.UTC(2026,10,11,0), H=3.6e6;
const a=E.sampleGrid(G,42.40,1.60,T0+4*H);       // dentro del bloque de lluvia (02:00–05:00 UTC): 3 mm/3 h
const b=E.sampleGrid(G,42.40,1.60,T0+8*H);
console.log(JSON.stringify({{a,b,step:G.stepH}}));
"""
        r = subprocess.run(["node", "-e", script], input=json.dumps(g), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["step"], 3)
        self.assertEqual(out["a"]["estado"], "ok")
        self.assertAlmostEqual(out["a"]["pr"], 1.0, places=9)
        self.assertAlmostEqual(out["b"]["pr"], 0.0, places=9)
        self.assertAlmostEqual(out["a"]["wind"], 20.0, places=9)
        self.assertAlmostEqual(out["a"]["t2m"], 5 + 10 * (42.40 - 42.30) + 0.1 * 4, places=6)
        self.assertAlmostEqual(out["a"]["elev"], 1500 + 100 * (1.60 - 1.45), places=6)


def run_node(script: str, stdin: str = "") -> dict:
    r = subprocess.run(["node", "-e", f"const E=require({ENGINE});\n" + script], input=stdin,
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class DaylightSaving(unittest.TestCase):
    """Cambios de hora europeos: la rejilla se pide y publica en UTC; la hora local solo se aplica al mostrarla."""

    def test_query_asks_open_meteo_for_utc(self):
        urls = []
        with patch.object(pirineo.pd, "get_json", side_effect=lambda url, timeout=60: urls.append(url) or fake_open_meteo(url)):
            pirineo.src_grid_om()
        self.assertIn("timezone=UTC", urls[0])
        self.assertIn("forecast_hours=48", urls[0])

    def test_blocks_stay_three_real_hours_across_both_changes(self):
        zones = (ZoneInfo("Europe/Madrid"), ZoneInfo("Europe/Paris"))
        # último domingo de marzo (02:00 CET → 03:00 CEST = 01:00 UTC) y de octubre (03:00 CEST → 02:00 CET = 01:00 UTC)
        for start in (datetime(2026, 3, 28, 12, tzinfo=timezone.utc), datetime(2026, 10, 24, 12, tzinfo=timezone.utc)):
            with patch.object(pirineo.pd, "get_json", side_effect=lambda url, timeout=60, s=start: fake_open_meteo(url, start=s)):
                g = pirineo.src_grid_om()
            utc = [datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for x in g["time"]]
            self.assertEqual(len(utc), 16)
            self.assertEqual({b - a for a, b in zip(utc, utc[1:])}, {timedelta(hours=3)}, start)
            offsets = set()
            for tz in zones:
                local = [u.astimezone(tz) for u in utc]
                self.assertEqual(len({x.isoformat() for x in local}), len(local))   # sin horas locales duplicadas
                # ni perdidas: la ida y vuelta a UTC es exacta. (Restar dos horas locales de la misma zona en Python da
                # la diferencia de reloj, 4 h o 2 h en el cambio; por eso las duraciones se calculan siempre en UTC.)
                self.assertEqual([x.astimezone(timezone.utc) for x in local], utc)
                offsets |= {x.utcoffset() for x in local}
            self.assertEqual(offsets, {timedelta(hours=1), timedelta(hours=2)})   # el cambio cae dentro de la rejilla
            self.assertEqual(g["fields"]["precipitation"][1][0], 3.0)              # bloque k=1: horas 3, 4 y 5 reales

    @unittest.skipUnless(shutil.which("node"), "Node requerido")
    def test_engine_rejects_grid_with_repeated_local_hour(self):
        """Si se publicasen horas locales sin desfase, la hora repetida de octubre debe fallar cerrado."""
        g = json.loads(REAL_GRID.read_text())
        g["time"] = ["2026-10-25T00:00", "2026-10-25T02:00", "2026-10-25T02:00"] + g["time"][3:]
        out = run_node(TRY_CREATE, json.dumps(g))
        self.assertFalse(out["ok"])
        self.assertIn("no crecientes", out["msg"])


class QuotaExhausted(unittest.TestCase):
    """429 de Open-Meteo: nunca se publica como rejilla; se sirve la anterior (≤ 6 h, marcada) o el motor falla cerrado."""

    def setUp(self):
        self.real = json.loads(REAL_429.read_text())

    def http_429(self, *a, **k):
        raise urllib.error.HTTPError("https://api.open-meteo.com/v1/forecast", 429, "Too Many Requests",
                                     self.real["cabeceras"], io.BytesIO(json.dumps(self.real["cuerpo"]).encode()))

    def test_http_429_raises_instead_of_building_a_grid(self):
        with patch.object(pirineo.pd, "get_json", side_effect=self.http_429):
            with self.assertRaises(urllib.error.HTTPError):
                pirineo.src_grid_om()

    def test_real_429_body_delivered_as_json_is_rejected(self):
        self.assertTrue(self.real["cuerpo"]["error"])
        with patch.object(pirineo.pd, "get_json", return_value=self.real["cuerpo"]):
            with self.assertRaisesRegex(ValueError, "64"):
                pirineo.src_grid_om()

    def test_cache_keeps_previous_grid_up_to_six_hours_then_fails(self):
        previous = json.loads(REAL_GRID.read_text())
        with tempfile.TemporaryDirectory() as d, patch.object(pirineo, "HOME", Path(d)), \
                patch.object(pirineo.pd, "get_json", side_effect=self.http_429):
            cache = Path(d) / "cache" / "malla.json"
            cache.parent.mkdir(parents=True)
            now = pirineo.pd.now_utc()
            cache.write_text(json.dumps({"t": (now - timedelta(hours=2)).isoformat(), "v": previous}))
            val, state = pirineo._cached("malla", 60, pirineo.src_grid_om)
            self.assertEqual(val, previous)
            self.assertIn("API falló (HTTPError)", state)
            cache.write_text(json.dumps({"t": (now - timedelta(hours=7)).isoformat(), "v": previous}))
            with self.assertRaises(urllib.error.HTTPError):
                pirineo._cached("malla", 60, pirineo.src_grid_om)

    @unittest.skipUnless(shutil.which("node"), "Node requerido")
    def test_status_placeholder_is_not_a_grid_for_the_engine(self):
        # Lo que build() publica sin rejilla: {"status": srcs["malla"]}, como el grid.json de producción con el 429.
        out = run_node(TRY_CREATE, json.dumps({"status": "error: HTTPError: HTTP Error 429: Too Many Requests"}))
        self.assertEqual(out, {"ok": False, "msg": "Rejilla inválida"})


class RealGridFixture(unittest.TestCase):
    """Rejilla publicada el 2026-12-08 con datos reales de Open-Meteo (tests/fixtures/README.md)."""

    @classmethod
    def setUpClass(cls):
        cls.g = json.loads(REAL_GRID.read_text())

    def test_contract_128_cells_7_fields_3h_48h_utc(self):
        g = self.g
        self.assertEqual(g["modelo"], pirineo.OM_MODELS[0])
        self.assertEqual((g["lats"], g["lons"]), (LATS, LONS))
        self.assertEqual(g["paso_h"], pirineo.GRID_STEP_H)
        self.assertEqual(sorted(g["fields"]), sorted(pirineo.GRID_VARS))
        t = [datetime.fromisoformat(x) for x in g["time"]]
        self.assertEqual(len(t), 16)
        self.assertTrue(all(x.tzinfo is None and x.minute == 0 for x in t))     # UTC sin desfase, como pide la consulta
        self.assertEqual({b - a for a, b in zip(t, t[1:])}, {timedelta(hours=3)})
        self.assertEqual(t[-1] - t[0] + timedelta(hours=3), timedelta(hours=48))
        for v, F in g["fields"].items():
            self.assertEqual(len(F), 16, v)
            self.assertTrue(all(len(r) == 128 for r in F), v)
        self.assertEqual(len(g["elev"]), 128)
        json.dumps(g, allow_nan=False)

    def test_cell_order_is_lat_major(self):
        e = lambda la, lo: self.g["elev"][LATS.index(la) * 16 + LONS.index(lo)]  # noqa: E731
        self.assertLess(e(42.35, 1.45), 900)       # La Seu d'Urgell (~690 m)
        self.assertLess(e(42.40, 1.90), 1300)      # fondo de la Cerdanya (~1100 m)
        self.assertGreater(max(self.g["elev"]), 2500)
        self.assertTrue(all(200 < z < 3200 for z in self.g["elev"]))

    def test_missing_values_are_null_never_zero(self):
        # Observado en el modelo real: la isocero llega vacía y el último bloque de lluvia está incompleto.
        F = self.g["fields"]
        self.assertTrue(all(x is None for r in F["freezing_level_height"] for x in r))
        self.assertTrue(all(x is None for x in F["precipitation"][-1]))
        self.assertTrue(all(isinstance(x, (int, float)) for r in F["temperature_2m"] for x in r))

    @unittest.skipUnless(shutil.which("node"), "Node requerido")
    def test_route_engine_evaluates_real_grid_and_marks_horizon_edge_unknown(self):
        out = run_node("""
const G=E.createGrid(JSON.parse(require('fs').readFileSync(0,'utf8')));
const pts=[]; for (let i=0;i<121;i++) pts.push(`<trkpt lat="${(42.40+0.002*i).toFixed(5)}" lon="1.9000"><ele>${1100+10*i}</ele></trkpt>`);
const prep=E.prepareTrack(E.parseGPX('<gpx><trk><trkseg>'+pts.join('')+'</trkseg></trk></gpx>'));
const ev=E.evaluateRoute(prep,G,{departMs:G.times[0]}); const sm=E.summarize(prep,ev);
const late=E.evaluateRoute(prep,G,{departMs:G.times[G.times.length-1]-3.6e6}); const sl=E.summarize(prep,late);
console.log(JSON.stringify({cov:sm.coverage, methods:[...new Set(ev.samples.map(s=>s.v&&s.v.tMethod))],
  wind:sm.hazards.viento.unknownFraction, rainLate:sl.hazards.lluvia.unknownFraction, covLate:sl.coverage}));
""", REAL_GRID.read_text())
        self.assertEqual(out["cov"]["ok"], 1)
        self.assertEqual(out["wind"], 0)
        self.assertEqual(out["methods"], ["estandar"])     # sin isocero real: 6,5 K/km; no se inventa la cota de 0 °C
        self.assertGreater(out["rainLate"], 0)             # borde del horizonte: lluvia UNKNOWN, no cero
        self.assertGreater(out["covLate"]["fueraHorizonte"], 0)


class NoRetryOn429(unittest.TestCase):
    """#32: ante 429 (cuota agotada) no se reintenta; ante un fallo transitorio sí."""

    def test_429_se_pide_una_sola_vez(self):
        from unittest.mock import patch
        import portinatx_degen as d
        err = urllib.error.HTTPError("https://api.open-meteo.com/v1/forecast", 429, "Too Many Requests", {}, None)
        with patch.object(d.urllib.request, "urlopen", side_effect=err) as uo, patch.object(d.time, "sleep") as sl:
            with self.assertRaises(RuntimeError):
                d.http_get("https://api.open-meteo.com/v1/forecast?x=1")
        self.assertEqual(uo.call_count, 1)
        sl.assert_not_called()

    def test_fallo_transitorio_si_se_reintenta(self):
        from unittest.mock import patch
        import portinatx_degen as d
        err = urllib.error.HTTPError("https://x.test/", 503, "Unavailable", {}, None)
        with patch.object(d.urllib.request, "urlopen", side_effect=err) as uo, patch.object(d.time, "sleep"):
            with self.assertRaises(RuntimeError):
                d.http_get("https://x.test/a", retries=2)
        self.assertEqual(uo.call_count, 3)


if __name__ == "__main__":
    unittest.main()
