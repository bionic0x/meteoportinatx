import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import alice37_hidrograma as h  # noqa: E402


class Hidrograma(unittest.TestCase):
    def test_sumas_diarias_publicadas(self):
        s = h.serie()
        for i, mm in enumerate((26.8, 68.8, 70.2)):
            self.assertAlmostEqual(sum(s[24 * i:24 * i + 24]), mm, places=6)

    def test_dias_utc_coinciden_con_la_prensa(self):
        s = h.serie()           # hora local: el día UTC empieza dos etiquetas más tarde
        self.assertAlmostEqual(sum(s[26:50]), 65.2, places=6)
        self.assertAlmostEqual(sum(s[50:]), 70.2, places=6)

    def test_conserva_el_volumen(self):
        e = h.exceso(h.repartir(h.serie()), 30.8)
        q = h.hidrograma(e, 100.0, 1.0)
        self.assertAlmostEqual(sum(q) * 3600 / h.PASOS, sum(e) * 1000, places=3)
        self.assertAlmostEqual(sum(e), h.lamina(165.8, 30.8), places=6)

    def test_sin_lluvia_no_hay_caudal(self):
        self.assertEqual(max(h.hidrograma(h.exceso([0.0] * 50, 30.8), 10, 1)), 0)

    def test_suelo_mas_absorbente_baja_el_pico(self):
        a, b = (h.pico("torrente_en_puente", p)["pico_m3s"] for p in (20.0, 50.0))
        self.assertGreater(a, b)

    def test_obra_solo_en_la_ladera(self):
        with self.assertRaises(ValueError):
            h.pico("torrente_en_puente", obra=True)

    def test_lluvia_equivalente_iguala_volumenes(self):
        for p0 in h.P0_PINAR_RANGO:
            hoy = h.lluvia_equivalente(100, p0)
            self.assertLess(hoy, 100)
            self.assertAlmostEqual(h.volumen_ladera(hoy, p0, True), h.volumen_ladera(100, p0), delta=3)

    def test_json_publicado_coincide(self):
        f = RAIZ / "docs/datos/alice31/hidrograma-alice.json"
        self.assertEqual(json.loads(f.read_text(encoding="utf-8")), h.informe())


if __name__ == "__main__":
    unittest.main()
