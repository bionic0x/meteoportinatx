"""NWP-EVO: evolución de las predicciones entre pasadas sobre capturas con el formato real de NWP-05."""
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("evo", ROOT / "scripts/nwp_evolucion.py")
evo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evo)
cap = evo.cap
UTC = timezone.utc
VALIDA0 = datetime(2026, 12, 20, 0, tzinfo=UTC)  # todas las pasadas cubren 20-12 00Z … 21-12 23Z
PTS = [{"id": "p1", "lat": 42.3, "lon": 1.9, "elevation": "nan"}]


def horas():
    return [(VALIDA0 + timedelta(hours=k)).strftime("%Y-%m-%dT%H:%M") for k in range(48)]


def perfil(t850, viento=(10.0, 270.0), sup=1200.0, t2=3.0, precip=0.5, sin_t500=False):
    """Una fila de perfil determinista con T por nivel lineal en altura, viento uniforme y precipitación constante."""
    n = 48
    h = {"time": horas(), "temperature_2m": [t2] * n, "wind_speed_10m": [viento[0] * 3.6] * n,
         "wind_direction_10m": [viento[1]] * n, "precipitation": [precip] * n}
    for p in cap.PERFIL_NIVELES:
        z = 1500.0 + (850 - p) * 12.0
        h[f"geopotential_height_{p}hPa"] = [z] * n
        if not (sin_t500 and p == 500):
            h[f"temperature_{p}hPa"] = [t850 - 6.5 * (z - 1500.0) / 1000] * n
        h[f"wind_speed_{p}hPa"] = [viento[0]] * n
        h[f"wind_direction_{p}hPa"] = [viento[1]] * n
    return [{"latitude": 42.3, "longitude": 1.9, "elevation": sup, "hourly": h,
             "hourly_units": {"wind_speed_10m": "km/h", **{f"wind_speed_{p}hPa": "m/s" for p in cap.PERFIL_NIVELES}}}]


def escribe(root, ciclo, filas, modelo="ecmwf_ifs025", familia="ecmwf"):
    raw = json.dumps(filas).encode()
    rec = cap.build_record(raw, modelo, "perfiles", "perfil", familia, PTS, ciclo + timedelta(hours=5),
                           {"ciclo_utc": ciclo.isoformat(), "ciclo_estado": "OK"})
    rec["unidades"] = filas[0]["hourly_units"]  # el proveedor las da por fila; la captura guarda las de la primera
    return cap.write_record(root, rec)


def ciclos(n):
    return [datetime(2026, 12, 18, 0, tzinfo=UTC) + timedelta(hours=6 * k) for k in range(n)]


def busca(inf, var, nivel, valida, modelo="ecmwf_ifs025"):
    for s in inf["series"]:
        if (s["variable"], s["nivel"], s["valida"], s["modelo"]) == (var, nivel, valida, modelo):
            return s
    raise AssertionError(f"sin serie {var} {nivel} {valida}")


class Fisica(unittest.TestCase):
    def test_isocero_interpola_y_ancla_en_superficie(self):
        col = [(1500.0, 2.0), (2400.0, -4.0)]
        self.assertAlmostEqual(evo.isocero(col, 1000.0, 5.0), 1500 + 900 * 2 / 6, places=0)
        self.assertEqual(evo.isocero(col, 1000.0, -1.0), 1002.0)  # columna helada: superficie (censurado)
        self.assertIsNone(evo.isocero([(1500.0, 5.0), (5500.0, 1.0)], 1000.0, 6.0))  # por encima del techo
        self.assertIsNone(evo.isocero([], None, None))

    def test_viento_vectorial_media_y_dispersion(self):
        # dos miembros opuestos: media vectorial nula, dispersión = módulo
        r = evo.resume_conjunto({0: evo._vec(10, 0), 1: evo._vec(10, 180)}, "vector")
        self.assertAlmostEqual(r["velocidad"], 0, places=6)
        self.assertAlmostEqual(r["dispersion"], 10, places=6)
        r = evo.resume_conjunto({0: evo._vec(10, 270)}, "vector")  # del oeste: u>0
        self.assertAlmostEqual(r["u"], 10, places=6)
        self.assertAlmostEqual(r["direccion"], 270, places=6)
        self.assertIsNone(r["dispersion"])  # determinista: UNKNOWN, no 0

    def test_acumulado_diario_incompleto_es_unknown(self):
        hs = horas()
        miembros = {0: [1.0] * 47 + [None]}
        v = evo.ventanas(hs, miembros, "acumulado", 6)
        # 20-12 = 01Z..21-12 00Z (24 h completas); 19-12 solo tiene la hora 00Z; 21-12 tiene el hueco
        self.assertEqual(v["2026-12-20"][1][0], 24.0)
        self.assertNotIn("2026-12-19", v)
        self.assertNotIn("2026-12-21", v)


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
        s = busca(inf, "t", 850, "2026-12-20T12:00:00Z")
        self.assertEqual(s["evolucion"]["n_pasadas"], 5)
        self.assertEqual(s["evolucion"]["clasificacion"], "DERIVA")
        self.assertEqual(s["evolucion"]["sentido"], "al alza")
        self.assertAlmostEqual(s["evolucion"]["neto"], 4.0, places=2)
        self.assertAlmostEqual(s["evolucion"]["pendiente_24h"], 4.0, places=2)  # 1 °C por 6 h
        self.assertEqual(s["evolucion"]["consistencia"], 1.0)
        self.assertEqual([p["plazo_h"] for p in s["pasadas"]], [60.0, 54.0, 48.0, 42.0, 36.0])
        iso = busca(inf, "isocero", "col", "2026-12-20T12:00:00Z")
        self.assertEqual(iso["evolucion"]["clasificacion"], "DERIVA")
        self.assertGreater(iso["evolucion"]["neto"], 0)
        g = busca(inf, "gamma_850_500", "col", "2026-12-20T12:00:00Z")
        self.assertEqual(g["evolucion"]["clasificacion"], "ESTABLE")  # se calienta toda la columna por igual
        self.assertAlmostEqual(g["pasadas"][-1]["media"], 6.5, places=2)

    def test_oscilacion_detectada(self):
        for k, c in enumerate(ciclos(6)):
            escribe(self.root, c, perfil(t850=-4.0 + (2.0 if k % 2 else 0.0)))
        s = busca(self.analiza(), "t", 850, "2026-12-20T12:00:00Z")
        self.assertEqual(s["evolucion"]["clasificacion"], "OSCILA")
        self.assertEqual(s["evolucion"]["cambios_signo"], 1.0)

    def test_viento_que_rola_es_revision_vectorial(self):
        dirs = [270, 250, 230, 210]
        for c, d in zip(ciclos(4), dirs):
            escribe(self.root, c, perfil(t850=-4, viento=(10.0, d)))
        inf = self.analiza()
        s = busca(inf, "viento", 700, "2026-12-20T12:00:00Z")
        ev = s["evolucion"]
        self.assertEqual(ev["giros_grados"], [-20.0, -20.0, -20.0])
        self.assertEqual(ev["giro_neto_grados"], -60.0)
        self.assertAlmostEqual(ev["neto"], 2 * 10 * math.sin(math.radians(30)), places=2)  # cuerda de 60°
        self.assertEqual(ev["clasificacion"], "DERIVA")
        sup = busca(inf, "viento", "sfc", "2026-12-20T12:00:00Z")  # km/h → m/s
        self.assertAlmostEqual(sup["pasadas"][0]["velocidad"], 10.0, places=2)

    def test_nivel_bajo_la_superficie_del_modelo_se_descarta(self):
        for c in ciclos(3):
            escribe(self.root, c, perfil(t850=-4, sup=1900.0))  # 925 hPa (z=600) y 850 (z=1500) bajo 1900 m
        inf = self.analiza()
        niveles = {s["nivel"] for s in inf["series"] if s["variable"] == "t"}
        self.assertNotIn(925, niveles)
        self.assertNotIn(850, niveles)
        self.assertIn(700, niveles)
        self.assertFalse([s for s in inf["series"] if s["variable"] == "gamma_850_500"])  # 850 no válido: UNKNOWN

    def test_precipitacion_diaria_y_ventanas_previas_al_ciclo(self):
        for k, c in enumerate(ciclos(3)):
            escribe(self.root, c, perfil(t850=-4, precip=0.5 + 0.25 * k))
        inf = self.analiza()
        s = busca(inf, "precip", "sfc", "2026-12-20")
        self.assertEqual([p["media"] for p in s["pasadas"]], [12.0, 18.0, 24.0])
        self.assertEqual(s["evolucion"]["clasificacion"], "DERIVA")
        # ninguna pasada incluye ventanas que empezaron antes de su ciclo
        for s in inf["series"]:
            self.assertTrue(all(p["plazo_h"] >= 0 for p in s["pasadas"]))

    def test_menos_de_tres_pasadas_es_insuficiente_y_martingala_unknown(self):
        for c in ciclos(2):
            escribe(self.root, c, perfil(t850=-4))
        inf = self.analiza()
        self.assertEqual(set(inf["resumen"]["por_clasificacion"]), {"INSUFICIENTE"})
        self.assertTrue(all(m["veredicto"] == "UNKNOWN" for m in inf["martingala"]))

    def test_martingala_detecta_persistencia_y_da_revision_esperada(self):
        # revisiones crecientes y persistentes en todas las horas: r > 0 significativo
        for k, c in enumerate(ciclos(6)):
            escribe(self.root, c, perfil(t850=-4.0 + 0.3 * k * k))
        inf = self.analiza()
        m = {x["variable"] + str(x["nivel"]): x for x in inf["martingala"]}
        self.assertEqual(m["t850"]["n_efectivo"], 4)  # 1 punto × 4 ternas de pasadas, no 32 horas válidas
        self.assertTrue(m["t850"]["significativo"])
        s = busca(inf, "t", 850, "2026-12-20T12:00:00Z")
        self.assertAlmostEqual(s["evolucion"]["revision_esperada"], round(m["t850"]["r"] * 2.7, 3), places=2)
        self.assertIn("experimental", s["evolucion"]["revision_esperada_nota"])

    def test_martingala_sin_estructura_no_predice(self):
        import random
        rnd = random.Random(7)
        for c in ciclos(8):
            escribe(self.root, c, perfil(t850=-4.0 + rnd.gauss(0, 1.5)))
        inf = self.analiza()
        s = busca(inf, "t", 850, "2026-12-20T12:00:00Z")
        mart = {x["variable"] + str(x["nivel"]): x for x in inf["martingala"]}["t850"]
        self.assertFalse(mart["significativo"])  # n_ef = 6 → banda 0,80: el ruido no se toma por señal
        self.assertIn("martingala", mart["veredicto"])
        self.assertIsNone(s["evolucion"]["revision_esperada"])

    def test_multimodelo_discrepancia(self):
        for k, c in enumerate(ciclos(4)):
            escribe(self.root, c, perfil(t850=-4.0 + k))
            escribe(self.root, c, perfil(t850=-4.0 - k), modelo="icon_seamless", familia="dwd")
        inf = self.analiza()
        mm = [m for m in inf["multimodelo"] if m["variable"] == "t" and m["nivel"] == 850
              and m["valida"] == "2026-12-20T12:00:00Z"]
        self.assertEqual(len(mm), 1)
        self.assertEqual(mm[0]["acuerdo_en_el_cambio"], "DISCREPANCIA")
        self.assertAlmostEqual(mm[0]["dispersion_entre_modelos"], 3.0, places=2)

    def test_excluye_capturas_sin_ciclo_y_no_escribe(self):
        escribe(self.root, ciclos(1)[0], perfil(t850=-4))
        raw = json.dumps(perfil(t850=-4)).encode()
        rec = cap.build_record(raw, "ecmwf_ifs025", "perfiles", "perfil", "ecmwf", PTS, ciclos(1)[0],
                               {"ciclo_estado": "UNVERIFIED"})
        cap.write_record(self.root, rec)
        antes = sorted(p.as_posix() for p in self.root.rglob("*"))
        inf = self.analiza()
        self.assertEqual(inf["fuente"]["capturas_usadas"], 1)
        self.assertEqual(len(inf["excluidos"]), 1)
        self.assertIn("sin ciclo", inf["excluidos"][0]["motivo"])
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
