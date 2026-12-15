"""NWP-EVO: evolución de las predicciones entre pasadas sobre capturas con el formato real de NWP-05."""
import gzip
import importlib.util
import json
import math
import random
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("evo", ROOT / "scripts/nwp_evolucion.py")
evo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evo)
cap = evo.cap
UTC = timezone.utc
VALIDA0 = datetime(2026, 12, 20, 0, tzinfo=UTC)  # todas las pasadas cubren 20-12 00Z … 21-12 23Z
V12 = "2026-12-20T12:00:00Z"


def horas():
    return [(VALIDA0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(48)]


def pts(n=1):
    return [{"id": f"p{i + 1}", "lat": 42.3, "lon": 1.9 + i / 10, "elevation": "nan"} for i in range(n)]


def perfil(t850, viento=(10.0, 270.0), sup=1200.0, t2=3.0, precip=0.5, n_puntos=1, unidades=None, sin_z=()):
    """Filas de perfil determinista: T lineal en altura, viento uniforme y precipitación constante (o una lista)."""
    n = 48
    pr = precip if isinstance(precip, list) else [precip] * n
    h = {"time": horas(), "temperature_2m": [t2] * n, "wind_speed_10m": [viento[0] * 3.6] * n,
         "wind_direction_10m": [viento[1]] * n, "precipitation": pr}
    for p in cap.PERFIL_NIVELES:
        z = 1500.0 + (850 - p) * 12.0
        if p not in sin_z:
            h[f"geopotential_height_{p}hPa"] = [z] * n
        h[f"temperature_{p}hPa"] = [t850 - 6.5 * (z - 1500.0) / 1000] * n
        h[f"wind_speed_{p}hPa"] = [viento[0]] * n
        h[f"wind_direction_{p}hPa"] = [viento[1]] * n
    u = {"wind_speed_10m": "km/h", **{f"wind_speed_{p}hPa": "m/s" for p in cap.PERFIL_NIVELES}, **(unidades or {})}
    return [{"latitude": 42.3, "longitude": 1.9, "elevation": sup, "hourly": h, "hourly_units": u}] * n_puntos


def escribe(root, ciclo, filas, modelo="ecmwf_ifs025", familia="ecmwf"):
    raw = json.dumps(filas).encode()
    rec = cap.build_record(raw, modelo, "perfiles", "perfil", familia, pts(len(filas)), ciclo + timedelta(hours=5),
                           {"ciclo_utc": ciclo.isoformat(), "ciclo_estado": "OK"})
    return cap.write_record(root, rec)


def ciclos(n):
    """n pasadas cada 6 h que terminan el 19-12 a las 18Z (todas anteriores a las horas válidas)."""
    fin = datetime(2026, 12, 19, 18, tzinfo=UTC)
    return [fin - timedelta(hours=6 * (n - 1 - k)) for k in range(n)]


def busca(inf, var, nivel, valida, modelo="ecmwf_ifs025", punto="p1"):
    for s in inf["series"]:
        if (s["variable"], s["nivel"], s["valida"], s["modelo"], s["punto"]) == (var, nivel, valida, modelo, punto):
            return s
    raise AssertionError(f"sin serie {var} {nivel} {valida}")


def mart(inf, var="t", nivel=850):
    return next(m for m in inf["martingala"] if m["variable"] == var and m["nivel"] == nivel)


class Fisica(unittest.TestCase):
    def test_isocero_estados_y_capa_calida(self):
        col = [(1500.0, 2.0), (2400.0, -4.0)]
        v, e = evo.isocero(col, 1000.0, 5.0)
        self.assertEqual(e, "ok")
        self.assertAlmostEqual(v, 1500 + 900 * 2 / 6, places=0)
        self.assertEqual(evo.isocero(col, 1000.0, -1.0), (1002.0, "helada"))  # censurado, marcado
        self.assertEqual(evo.isocero([(1500.0, 5.0), (5500.0, 1.0)], 1000.0, 6.0), (None, "sobre_techo"))
        self.assertEqual(evo.isocero([], None, None), (None, None))
        # capa cálida en altura: primer paso abajo, y la capa se marca aparte
        calida = [(1200.0, -2.0), (2000.0, 2.0), (3000.0, -5.0)]
        self.assertEqual(evo.isocero(calida, 1000.0, 1.0)[1], "ok")
        self.assertEqual(evo.capa_calida(calida, 1000.0, 1.0), 1.0)
        self.assertEqual(evo.capa_calida(col, 1000.0, 5.0), 0.0)
        self.assertIsNone(evo.capa_calida([], None, None))

    def test_viento_vectorial_media_y_dispersion_muestral(self):
        r = evo.resume_conjunto({0: evo._vec(10, 0), 1: evo._vec(10, 180)}, "vector")
        self.assertAlmostEqual(r["velocidad"], 0, places=6)
        self.assertAlmostEqual(r["dispersion"], math.sqrt(200), places=2)  # n − 1, como en los escalares
        e = evo.resume_conjunto({0: 0.0, 1: 10.0}, "escalar")
        self.assertAlmostEqual(e["dispersion"], math.sqrt(50), places=2)
        r = evo.resume_conjunto({0: evo._vec(10, 270)}, "vector")  # del oeste: u > 0
        self.assertAlmostEqual(r["u"], 10, places=6)
        self.assertAlmostEqual(r["direccion"], 270, places=6)
        self.assertIsNone(r["dispersion"])  # determinista: UNKNOWN, no 0

    def test_acumulado_diario_hora_fin_de_intervalo_y_incompleto(self):
        miembros = {0: [float(k) for k in range(47)] + [None]}
        v = evo.ventanas(horas(), miembros, "acumulado", 6)
        self.assertEqual(v["2026-12-20"][1][0], float(sum(range(1, 25))))  # 01Z … 00Z del día siguiente
        self.assertNotIn("2026-12-19", v)
        self.assertNotIn("2026-12-21", v)

    def test_sin_cambios_metricas_no_definidas(self):
        pas = [{"ciclo": f"2026-12-1{k}T00:00:00Z", "media": 1.0, "dispersion": None} for k in range(4)]
        ev = evo.evoluciona(pas, "escalar", 1.0)
        self.assertEqual(ev["clasificacion"], "ESTABLE")
        self.assertIsNone(ev["consistencia"])
        self.assertIsNone(ev["cambios_signo"])

    def test_giro_solo_con_viento_apreciable(self):
        pas = []
        for k, d in enumerate([0, 90, 180]):
            r = evo.resume_conjunto({0: evo._vec(0.5, d)}, "vector")
            pas.append({**r, "ciclo": f"2026-12-1{k}T00:00:00Z"})
        ev = evo.evoluciona(pas, "vector", 3.0)
        self.assertEqual(ev["giros_grados"], [None, None])
        self.assertIsNone(ev["giro_neto_grados"])


class Evolucion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def analiza(self, **kw):
        return evo.analiza(self.root, clock=lambda: datetime(2026, 12, 15, tzinfo=UTC), **kw)

    def test_deriva_calida_monotona_en_850_y_isocero_sube(self):
        for k, c in enumerate(ciclos(5)):
            self.assertEqual(escribe(self.root, c, perfil(t850=-4.0 + 1.0 * k)), "escrito")
        inf = self.analiza()
        s = busca(inf, "t", 850, V12)
        ev = s["evolucion"]
        self.assertEqual((ev["n_pasadas"], ev["clasificacion"], ev["sentido"]), (5, "DERIVA", "al alza"))
        self.assertAlmostEqual(ev["neto"], 4.0, places=2)
        self.assertAlmostEqual(ev["pendiente_24h"], 4.0, places=2)  # 1 °C por 6 h
        self.assertEqual(ev["consistencia"], 1.0)
        self.assertEqual([p["plazo_h"] for p in s["pasadas"]], [42.0, 36.0, 30.0, 24.0, 18.0])
        iso = busca(inf, "isocero", "col", V12)
        self.assertEqual(iso["evolucion"]["clasificacion"], "DERIVA")
        self.assertGreater(iso["evolucion"]["neto"], 0)
        g = busca(inf, "gamma_850_500", "col", V12)
        self.assertEqual(g["evolucion"]["clasificacion"], "ESTABLE")  # se calienta toda la columna por igual
        self.assertAlmostEqual(g["pasadas"][-1]["media"], 6.5, places=2)

    def test_deriva_fria_sentido_y_consistencia_positiva(self):
        for k, c in enumerate(ciclos(4)):
            escribe(self.root, c, perfil(t850=-1.0 - 1.5 * k))
        ev = busca(self.analiza(), "t", 850, V12)["evolucion"]
        self.assertEqual((ev["clasificacion"], ev["sentido"], ev["consistencia"]), ("DERIVA", "a la baja", 1.0))

    def test_columna_helada_no_entra_en_el_isocero(self):
        for k, c in enumerate(ciclos(3)):
            escribe(self.root, c, perfil(t850=-8.0, t2=-3.0 + 2.0 * k))  # helada, helada, T2m = 1 °C
        inf = self.analiza()
        iso = busca(inf, "isocero", "col", V12)
        self.assertEqual(len(iso["pasadas"]), 1)  # las dos censuradas no se promedian
        hel = busca(inf, "columna_helada", "col", V12)
        self.assertEqual([p["media"] for p in hel["pasadas"]], [1.0, 1.0, 0.0])

    def test_oscilacion_detectada(self):
        for k, c in enumerate(ciclos(6)):
            escribe(self.root, c, perfil(t850=-4.0 + (2.0 if k % 2 else 0.0)))
        ev = busca(self.analiza(), "t", 850, V12)["evolucion"]
        self.assertEqual((ev["clasificacion"], ev["cambios_signo"]), ("OSCILA", 1.0))

    def test_viento_que_rola_es_revision_vectorial(self):
        for c, d in zip(ciclos(4), [270, 250, 230, 210]):
            escribe(self.root, c, perfil(t850=-4, viento=(10.0, d)))
        inf = self.analiza()
        ev = busca(inf, "viento", 700, V12)["evolucion"]
        self.assertEqual(ev["giros_grados"], [-20.0, -20.0, -20.0])
        self.assertEqual(ev["giro_neto_grados"], -60.0)
        self.assertAlmostEqual(ev["neto"], 2 * 10 * math.sin(math.radians(30)), places=2)  # cuerda de 60°
        self.assertEqual(ev["clasificacion"], "DERIVA")
        sup = busca(inf, "viento", "sfc", V12)  # km/h → m/s
        self.assertAlmostEqual(sup["pasadas"][0]["velocidad"], 10.0, places=2)

    def test_nivel_bajo_la_superficie_o_sin_geopotencial_se_descarta(self):
        for c in ciclos(3):
            escribe(self.root, c, perfil(t850=-4, sup=1900.0, sin_z=(600,)))  # 925 y 850 bajo 1900 m; 600 sin z
        inf = self.analiza()
        niveles = {s["nivel"] for s in inf["series"] if s["variable"] == "t"}
        self.assertTrue({925, 850, 600}.isdisjoint(niveles))
        self.assertIn(700, niveles)
        self.assertFalse([s for s in inf["series"] if s["variable"] == "gamma_850_500"])

    def test_unidad_inesperada_se_descarta(self):
        for c in ciclos(3):
            escribe(self.root, c, perfil(t850=-4, unidades={"temperature_850hPa": "°F"}))
        niveles = {s["nivel"] for s in self.analiza()["series"] if s["variable"] == "t"}
        self.assertNotIn(850, niveles)
        self.assertIn(700, niveles)

    def test_precipitacion_diaria(self):
        for k, c in enumerate(ciclos(3)):
            escribe(self.root, c, perfil(t850=-4, precip=0.5 + 0.25 * k))
        s = busca(self.analiza(), "precip", "sfc", "2026-12-20")
        self.assertEqual([p["media"] for p in s["pasadas"]], [12.0, 18.0, 24.0])
        self.assertEqual(s["evolucion"]["clasificacion"], "DERIVA")

    def test_ventanas_que_empiezan_antes_del_ciclo_no_cuentan(self):
        for c in ciclos(2) + [datetime(2026, 12, 20, 6, tzinfo=UTC)]:
            escribe(self.root, c, perfil(t850=-4))
        inf = self.analiza()
        self.assertEqual(len(busca(inf, "t", 850, "2026-12-20T00:00:00Z")["pasadas"]), 2)
        s06 = busca(inf, "t", 850, "2026-12-20T06:00:00Z")
        self.assertEqual([p["plazo_h"] for p in s06["pasadas"]], [18.0, 12.0, 0.0])
        self.assertEqual(len(busca(inf, "precip", "sfc", "2026-12-20")["pasadas"]), 2)  # el día ya había empezado
        self.assertTrue(all(p["plazo_h"] >= 0 for s in inf["series"] for p in s["pasadas"]))

    def test_conjunto_dispersion_cuantiles_y_convergencia(self):
        modelo = "icon_eu_eps"
        p = [{"id": "e1", "lat": 42.3, "lon": 1.9, "elevation": 1600}]
        for k, c in enumerate(ciclos(4)):
            sd = 4.0 - k  # 4, 3, 2, 1: el conjunto se estrecha
            h = {"time": horas()}
            for m, off in enumerate([-1.5, -0.5, 0.5, 1.5]):
                h[f"temperature_2m_member{m + 1:02d}"] = [off * sd] * 48
            raw = json.dumps([{"latitude": 42.3, "longitude": 1.9, "elevation": 1600, "hourly": h,
                               "hourly_units": {"temperature_2m": "°C"}}]).encode()
            rec = cap.build_record(raw, modelo, "operacional", "ensemble", "dwd", p, c + timedelta(hours=5),
                                   {"ciclo_utc": c.isoformat(), "ciclo_estado": "OK"})
            cap.write_record(self.root, rec)
        s = busca(self.analiza(), "t", "sfc", V12, modelo=modelo, punto="e1")
        first = s["pasadas"][0]
        self.assertEqual(first["n"], 4)
        self.assertAlmostEqual(first["dispersion"], 4 * math.sqrt(5 / 3), places=2)  # muestral
        self.assertAlmostEqual(first["p10"], -6.0 + 0.3 * 4, places=2)
        ev = s["evolucion"]
        self.assertEqual(ev["dispersion_tendencia"], "converge")
        self.assertLess(ev["dispersion_pendiente_24h"], 0)
        self.assertEqual(ev["clasificacion"], "ESTABLE")  # la media no cambia

    def test_insuficiente_y_martingala_unknown(self):
        for c in ciclos(2):
            escribe(self.root, c, perfil(t850=-4))
        inf = self.analiza()
        self.assertEqual(set(inf["resumen"]["por_clasificacion"]), {"INSUFICIENTE"})
        self.assertTrue(all(m["veredicto"].startswith("UNKNOWN") for m in inf["martingala"]))

    def test_paseo_aleatorio_con_varios_puntos_no_da_falso_positivo(self):
        rnd, t = random.Random(11), -4.0
        for c in ciclos(40):
            t += rnd.gauss(0, 1.0)
            escribe(self.root, c, perfil(t850=t, n_puntos=6))
        m = mart(self.analiza())
        self.assertEqual(m["n_efectivo"], 38)  # ternas de pasadas, no × 6 puntos ni × horas
        self.assertEqual((m["autocorrelacion"], m["sesgo"]), ("no_detectada", "no_detectado"))
        self.assertIn("compatible con martingala (no lo demuestra)", m["veredicto"])
        self.assertFalse(m["significativo"])
        # Bonferroni: el umbral se reparte entre todas las pruebas del informe
        self.assertGreater(m["n_pruebas"], 1)
        self.assertAlmostEqual(m["umbral_z"], NormalDist().inv_cdf(1 - 0.05 / (2 * m["n_pruebas"])), places=2)

    def test_niveles_independientes_dan_vaiven(self):
        rnd = random.Random(5)
        for c in ciclos(60):
            escribe(self.root, c, perfil(t850=-4.0 + rnd.gauss(0, 1.5)))
        m = mart(self.analiza())
        self.assertEqual(m["autocorrelacion"], "vaiven")  # r esperado −0,5
        self.assertTrue(m["significativo"])

    def test_sesgo_de_revision_aunque_no_haya_autocorrelacion(self):
        rnd, t = random.Random(3), -8.0
        for c in ciclos(12):
            t += 1.0 + rnd.gauss(0, 0.3)
            escribe(self.root, c, perfil(t850=t))
        m = mart(self.analiza())
        self.assertEqual(m["sesgo"], "al_alza")
        self.assertNotIn("compatible", m["veredicto"])
        self.assertEqual(busca(self.analiza(), "t", 850, V12)["evolucion"]["clasificacion"], "DERIVA")
        self.assertNotIn("revision_esperada", busca(self.analiza(), "t", 850, V12)["evolucion"])

    def test_multimodelo_discrepancia_y_ciclos_declarados(self):
        for k, c in enumerate(ciclos(4)):
            escribe(self.root, c, perfil(t850=-4.0 + k))
            if k < 3:
                escribe(self.root, c, perfil(t850=-4.0 - k), modelo="icon_seamless", familia="dwd")
        mm = [m for m in self.analiza()["multimodelo"] if m["variable"] == "t" and m["nivel"] == 850
              and m["valida"] == V12]
        self.assertEqual(len(mm), 1)
        self.assertEqual(mm[0]["acuerdo_en_el_cambio"], "DISCREPANCIA")
        self.assertTrue(mm[0]["ciclos_distintos"])
        self.assertEqual(set(mm[0]["plazos_h"].values()), {18.0, 24.0})
        self.assertAlmostEqual(mm[0]["dispersion_entre_modelos"], 2.5, places=2)

    def test_excluye_capturas_sin_ciclo_o_no_verificadas_y_no_escribe(self):
        escribe(self.root, ciclos(1)[0], perfil(t850=-4))
        raw = json.dumps(perfil(t850=-4)).encode()
        rec = cap.build_record(raw, "ecmwf_ifs025", "perfiles", "perfil", "ecmwf", pts(), ciclos(1)[0],
                               {"ciclo_estado": "UNVERIFIED"})
        cap.write_record(self.root, rec)
        # un fichero con ruta de ciclo pero estado no OK (p. ej. INCOHERENTE) tampoco se usa
        rec2 = dict(rec, tiempos={**rec["tiempos"], "inicializacion_utc": "2026-12-18T00:00:00+00:00",
                                  "inicializacion_estado": "INCOHERENTE"})
        f = self.root / "perfiles/ecmwf_ifs025/2026/12/18/0000Z.json.gz"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(gzip.compress(json.dumps(rec2).encode()))
        antes = sorted(p.as_posix() for p in self.root.rglob("*"))
        inf = self.analiza()
        self.assertEqual(inf["fuente"]["capturas_usadas"], 1)
        self.assertEqual(sorted(e["motivo"].split(" (")[0] for e in inf["excluidos"]),
                         ["ciclo no verificado", "sin ciclo verificado"])
        self.assertEqual(antes, sorted(p.as_posix() for p in self.root.rglob("*")))
        self.assertIn("No es un aviso oficial", inf["aviso"])

    def test_cli_y_markdown(self):
        for k, c in enumerate(ciclos(3)):
            escribe(self.root, c, perfil(t850=-4.0 + 2 * k))
        out, md = self.root / "inf.json", self.root / "inf.md"
        self.assertEqual(evo.main(["analiza", "--root", str(self.root), "--pista", "perfiles",
                                   "--out", str(out), "--md", str(md)]), 0)
        inf = json.loads(out.read_text(encoding="utf-8"))
        self.assertGreater(inf["resumen"]["series"], 0)
        texto = md.read_text(encoding="utf-8")
        self.assertIn("martingala", texto)
        self.assertIn("DERIVA", texto)
        with self.assertRaises(SystemExit):
            evo.main(["analiza", "--root", str(self.root), "--paso-h", "5"])


if __name__ == "__main__":
    unittest.main()
