"""Sombra earthlens del sondeo de 700 hPa: puertas de comparación (datos SINTÉTICOS) y aislamiento de la licencia.

El núcleo `comparar` es solo biblioteca estándar: estas pruebas no necesitan earthlens, numpy ni red.
"""
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import era5_700_earthlens_sombra as s  # noqa: E402

LATS = [42.25, 42.5, 42.75, 43.0]
LONS = [1.25, 1.5, 1.75, 2.0, 2.25, 2.5]
TIEMPOS = [f"2025-01-{d:02d}T{h:02d}" for d in range(1, 4) for h in (0, 12)]


def campo(lats=LATS, lons=LONS, tiempos=TIEMPOS, f=1.0, dlat=0.0, hueco=None):
    out = {}
    for i, t in enumerate(tiempos):
        out[t] = {}
        for la in lats:
            for lo in lons:
                u = (6 + 4 * math.sin(i + la)) * f
                v = (3 + 2 * math.cos(i - lo)) * f
                out[t][(round(la + dlat, 6), lo)] = (None, None) if hueco == (t, la, lo) else (u, v)
    return out


class Puertas(unittest.TestCase):
    def estados(self, res):
        return {p["puerta"]: p["estado"] for p in res["puertas"]}

    def test_identicos_pasan_todas(self):
        res = s.comparar(campo(), campo())
        self.assertEqual(res["veredicto"], "PASS")
        self.assertEqual(set(self.estados(res)), {"G1_MALLA", "G2_TIEMPOS", "G3_UNIDADES", "G4_CELDAS",
                                                  "G5_DERIVADO", "G6_HUECOS"})

    def test_caja_mayor_de_earthlens_pasa_si_contiene_las_celdas(self):
        # earthlens ajusta la caja a 0,125°: puede traer celdas de más, que no entran en el derivado
        mayor = campo(lats=LATS + [43.25], lons=[1.0] + LONS)
        res = s.comparar(campo(), mayor)
        self.assertEqual(res["veredicto"], "PASS")
        g5 = next(p for p in res["puertas"] if p["puerta"] == "G5_DERIVADO")
        self.assertIsNotNone(g5["metricas"]["sesgo_velocidad_si_caja_earthlens_sin_recortar_ms"])

    def test_medio_paso_falla_en_g1(self):
        res = s.comparar(campo(), campo(dlat=0.125))
        g1 = next(p for p in res["puertas"] if p["puerta"] == "G1_MALLA")
        self.assertEqual(g1["estado"], "FAIL")
        self.assertTrue(g1["metricas"]["medio_paso"])
        self.assertEqual(res["veredicto"], "FAIL")

    def test_kmh_falla_en_g3(self):
        res = s.comparar(campo(), campo(f=3.6))
        g3 = next(p for p in res["puertas"] if p["puerta"] == "G3_UNIDADES")
        self.assertEqual(g3["estado"], "FAIL")
        self.assertEqual(g3["metricas"]["sospecha"], "km/h frente a m/s")

    def test_instante_ausente_falla_en_g2(self):
        res = s.comparar(campo(), campo(tiempos=TIEMPOS[:-1]))
        self.assertEqual(self.estados(res)["G2_TIEMPOS"], "FAIL")

    def test_diferencia_pequena_por_encima_de_tolerancia_falla_en_g4(self):
        b = campo()
        t, c = TIEMPOS[0], (42.5, 1.5)
        b[t][c] = (b[t][c][0] + 0.05, b[t][c][1])
        self.assertEqual(self.estados(s.comparar(campo(), b))["G4_CELDAS"], "FAIL")

    def test_hueco_nuevo_falla_en_g6_y_no_cuenta_como_cero(self):
        res = s.comparar(campo(), campo(hueco=(TIEMPOS[1], 42.5, 1.5)))
        self.assertEqual(self.estados(res)["G6_HUECOS"], "FAIL")
        self.assertEqual(self.estados(res)["G4_CELDAS"], "PASS")     # el hueco no se compara como 0

    def test_sin_datos_no_pasa(self):
        self.assertEqual(s.comparar({}, {})["veredicto"], "FAIL")

    def test_rumbo_circular(self):
        self.assertAlmostEqual(s._dif_rumbo(359.9, 0.1), 0.2, places=6)


class AislamientoLicencia(unittest.TestCase):
    """earthlens es GPL-3.0-only: solo puede aparecer en la sombra, su flujo y sus requisitos."""

    PERMITIDOS = {"scripts/era5_700_earthlens_sombra.py", "scripts/requirements-earthlens-sombra.txt",
                  ".github/workflows/era5-700-earthlens-sombra.yml", "tests/test_era5_700_earthlens_sombra.py"}

    def test_earthlens_no_entra_en_el_motor_ni_en_el_paquete(self):
        for p in list((ROOT / "src").rglob("*")) + [ROOT / "scripts" / "build.py", ROOT / "scripts" / "build_site.py"]:
            if p.is_file() and p.suffix in (".py", ".js", ".html", ".json", ".txt"):
                self.assertNotIn("earthlens", p.read_text(encoding="utf-8", errors="ignore").lower(), str(p))

    def test_solo_los_archivos_de_la_sombra_lo_importan_o_instalan(self):
        pat = re.compile(r"(import\s+earthlens|from\s+earthlens|earthlens\[|pip install[^\n]*earthlens)")
        for p in ROOT.rglob("*"):
            rel = p.relative_to(ROOT).as_posix()
            if not p.is_file() or rel.startswith((".git/", "docs/")) or p.suffix not in (".py", ".yml", ".txt", ".sh"):
                continue
            if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
                self.assertIn(rel, self.PERMITIDOS)

    def test_import_perezoso(self):
        texto = (ROOT / "scripts" / "era5_700_earthlens_sombra.py").read_text(encoding="utf-8")
        cabecera = texto.split("def ", 1)[0]
        self.assertNotIn("import earthlens", cabecera)
        self.assertNotIn("from earthlens", cabecera)
        self.assertIn("earthlens[ecmwf]==0.35.1", (ROOT / "scripts" / "requirements-earthlens-sombra.txt").read_text())


if __name__ == "__main__":
    unittest.main()
