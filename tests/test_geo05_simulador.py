"""GEO-05 E4: simulador paramétrico (sin red). Propagación de UNKNOWN, techo hidráulico y conservación."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gs", ROOT / "scripts/geo05_simulador.py")
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)
P = gs.SUPUESTOS["central"]


class Simulador(unittest.TestCase):
    def test_every_assumption_has_reason(self):
        for esc in gs.SUPUESTOS.values():
            self.assertEqual(set(esc), set(gs.MOTIVOS))

    def test_production_fraction_and_water_temperature(self):
        self.assertEqual(gs.f_produccion(-1.0, P, 1.0), 0.0)
        self.assertEqual(gs.f_produccion(-8.0, P, 1.0), 1.0)
        self.assertIsNone(gs.f_produccion(None, P, 1.0))
        self.assertGreater(gs.f_produccion(-4.0, P, 1.0), gs.f_produccion(-4.0, P, 5.0))

    def test_unknown_tw_stays_unknown_and_wind_stops(self):
        a = {"tw_central": [None, -8.0, -8.0], "viento_ms": [1.0, 1.0, 20.0]}
        s = gs.produccion_activo(a, P)
        self.assertIsNone(s[0])
        self.assertAlmostEqual(s[1], P["q_nom_ls"] * 3.6)
        self.assertEqual(s[2], 0.0)

    def test_hydraulic_ceiling(self):
        lim, horas = gs.limitar_hidraulica([[60.0, 10.0], [60.0, None]], 100.0)
        self.assertAlmostEqual(lim[0][0] + lim[1][0], 100.0)
        self.assertEqual(horas, 1)
        self.assertIsNone(lim[1][1])
        same, h0 = gs.limitar_hidraulica([[60.0]], None)
        self.assertEqual((same, h0), ([[60.0]], 0))

    def test_conservation_cold_retains_warm_melts_and_compacts(self):
        frio = [{"iso": f"2026-12-02T{h % 24:02d}:00", "t": -8.0, "tw": -9.0, "v": 1.0, "pr": 0.0} for h in range(72)]
        c = gs.conservacion(100.0, 400.0, frio, 0.5, P)
        self.assertGreater(c[72][0], 95.0)
        self.assertGreater(c[72][1], c[24][1])  # compacta
        calido = [dict(m, t=6.0, tw=3.0) for m in frio]
        self.assertLess(gs.conservacion(100.0, 400.0, calido, 0.5, P)[72][0], 80.0)
        corto = gs.conservacion(100.0, 400.0, frio[:30], 0.5, P)
        self.assertIsNone(corto[48])  # fuera del horizonte: UNKNOWN, no cero

    def test_unknown_wind_and_rain_are_counted_not_zeroed(self):
        m = [{"iso": f"2026-12-02T{h:02d}:00", "t": -5.0, "tw": -7.0, "v": None, "pr": None} for h in range(30)]
        c = gs.conservacion(50.0, 400.0, m, 0.5, P)
        self.assertEqual(c["horas_sin_dato"]["viento"], 24 + 6)
        self.assertEqual(c["horas_sin_dato"]["precipitacion"], 30)

    def test_true_median_and_prorated_ceiling(self):
        self.assertEqual(gs.mediana([1, 2, 3, 4]), 2.5)
        self.assertEqual(gs.mediana([None, 5]), 5)
        self.assertAlmostEqual(gs.techo_ambito(6250, 573, 795), 6250 * 573 / 795)
        self.assertEqual(gs.techo_ambito(6250, 900, 795), 6250)
        self.assertIsNone(gs.techo_ambito(None, 10, 795))

    def test_resort_without_assets_is_unknown(self):
        D = {"tiempos": ["2026-12-01T00:00"], "activos": []}
        out = gs.simular(D, {}, {})
        self.assertEqual(out["escenarios"]["central"]["la-molina"]["estado"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
