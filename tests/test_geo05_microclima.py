"""GEO-05 E3: perfil vertical, clases de Tw, microclima, viento y ventanas (sin red)."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gm", ROOT / "scripts/geo05_microclima.py")
gm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gm)


class Microclima(unittest.TestCase):
    def test_classes_match_proposal(self):
        self.assertEqual([gm.clase_tw(x) for x in (-7, -5, -3, -1.5, 0, None)],
                         ["optima", "eficiente", "limitada", "marginal", "desfavorable", "UNKNOWN"])

    def test_profile_keeps_inversion(self):
        # superficie a 1600 m con -6 °C y nivel a 2000 m con -2 °C (inversión): a 1800 m debe salir -4
        pts = gm.perfil(1600, -6.0, -8.0, [(2000, -2.0, 60.0), (1500, 5.0, 50.0)])
        self.assertEqual(len(pts), 2)  # el nivel por debajo de la superficie se descarta
        t, td, marca = gm.en_cota(pts, 1802)
        self.assertAlmostEqual(t, -4.0, delta=0.05)
        self.assertEqual(marca, "")
        self.assertEqual(gm.en_cota(pts, 1500)[2], "bajo_superficie_modelo")
        self.assertEqual(gm.en_cota(pts, 3000)[2], "sobre_perfil")

    def test_micro_cooling_only_night_calm_hollows(self):
        self.assertEqual(gm.enfriamiento_micro(2.0, -50, 1.0, noche=False), 0.0)
        self.assertEqual(gm.enfriamiento_micro(2.0, 30, 1.0, noche=True), 0.0)
        self.assertAlmostEqual(gm.enfriamiento_micro(2.0, -50, 1.0, noche=True), 1.0)
        self.assertAlmostEqual(gm.enfriamiento_micro(2.0, -50, 4.0, noche=True), 0.5)
        self.assertEqual(gm.enfriamiento_micro(2.0, -50, 8.0, noche=True), 0.0)

    def test_wind_factor_and_unknown_sector(self):
        f, m = gm.factor_viento({"N": 10.0, "NW": None, "W": 0.0, "S": -10.0}, 5.0)
        self.assertAlmostEqual(f, 0.7)
        self.assertEqual(gm.factor_viento({"N": 10.0}, 100.0)[1], "sx_UNKNOWN")
        self.assertEqual(gm.factor_viento({}, None)[1], "sx_UNKNOWN")

    def test_windows_need_min_hours(self):
        c = ["limitada"] * 3 + ["marginal"] + ["optima"] * 5 + ["UNKNOWN"]
        t = [f"h{i}" for i in range(len(c))]
        self.assertEqual(gm.ventanas(c, t), [{"desde": "h4", "horas": 5}])


if __name__ == "__main__":
    unittest.main()
