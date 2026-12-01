"""GEO-05: índices de relieve (Sx de Winstral, horizonte y radiación potencial) sobre superficies sintéticas."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gr", ROOT / "scripts/geo05_relieve.py")
gr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gr)


class Relieve(unittest.TestCase):
    def test_sx_sheltered_vs_exposed_on_ramp(self):
        # rampa que sube hacia el norte: con viento del N el punto está abrigado; con viento del S, expuesto
        z = lambda x, y: 0.2 * y  # noqa: E731
        self.assertGreater(gr.sx(z, 0, 0, 0, 0.0), 5)
        self.assertLess(gr.sx(z, 0, 0, 0, 180.0), -5)

    def test_sx_unknown_outside_dem(self):
        self.assertIsNone(gr.sx(lambda x, y: None, 0, 0, 0, 0.0))

    def test_radiation_south_beats_north_in_december_and_horizon_shades(self):
        sur = gr.radiacion_potencial(42.5, 25, 180, 355)
        norte = gr.radiacion_potencial(42.5, 25, 0, 355)
        self.assertGreater(sur, 3 * norte)
        tapado = gr.radiacion_potencial(42.5, 25, 180, 355, hfun=lambda az: 40.0)
        self.assertEqual(tapado, 0.0)

    def test_solar_noon_elevation_winter_solstice(self):
        el, az = gr.sol(42.5, 355, 12.0)
        self.assertAlmostEqual(el, 90 - 42.5 - 23.44, delta=0.5)
        self.assertAlmostEqual(az, 180, delta=1)


if __name__ == "__main__":
    unittest.main()
