"""GEO-07: núcleo del estudio de error T_s frente a θ (sin red)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import geo07_ts_theta as g  # noqa: E402


def adiabatic(z, t0_k=290.0, p0=1000.0):
    """Columna hidrostática con gradiente adiabático seco: θ y T_s son constantes con la altura."""
    t = t0_k - g.G * z / g.CP
    p = p0 * (t / t0_k) ** (1 / g.KAPPA)
    return t - 273.15, p


class Core(unittest.TestCase):
    def test_theta_reference_level(self):
        self.assertAlmostEqual(g.theta(10.0, 1000.0), 283.15)

    def test_dry_adiabatic_column_gives_zero_error(self):
        sa = {"2020-01-01T00:00": adiabatic(1971)}
        sb = {"2020-01-01T00:00": adiabatic(1096)}
        (_, e, dth, dts), = g.pair_errors(sa, sb, 1971, 1096)
        self.assertAlmostEqual(dth, 0, places=6)
        self.assertAlmostEqual(dts, 0, places=6)
        self.assertAlmostEqual(e, 0, places=6)

    def test_pressure_anomaly_creates_error_proxy_cannot_see(self):
        ta, pa = adiabatic(1971)
        sa = {"k": (ta, pa - 5)}                                # 5 hPa menos en una estación
        sb = {"k": adiabatic(1096)}
        (_, e, _, dts), = g.pair_errors(sa, sb, 1971, 1096)
        self.assertAlmostEqual(dts, 0, places=6)                # T_s no ve la presión
        self.assertGreater(e, 0.4)                              # θ sí: ~0,5 K por 5 hPa a ~800 hPa

    def test_hourly_filter_and_validity(self):
        rows = [{"data_lectura": "2020-01-01T00:00:00.000", "valor_lectura": "1.5"},
                {"data_lectura": "2020-01-01T00:30:00.000", "valor_lectura": "2.0"},
                {"data_lectura": "2020-01-01T01:00:00.000", "valor_lectura": "x"}]
        self.assertEqual(g.hourly(rows), {"2020-01-01T00:00": 1.5})
        self.assertFalse(g.valid(None, 850))
        self.assertFalse(g.valid(5, 300))
        self.assertTrue(g.valid(5, 850))

    def test_describe_counts_and_missing_hours(self):
        sa = {"a": (5.0, 800.0), "b": (6.0, 801.0)}
        sb = {"a": (8.0, 880.0)}                                # 'b' solo en una estación: no se empareja
        d = g.describe(g.pair_errors(sa, sb, 1971, 1096))
        self.assertEqual(d["n"], 1)
        self.assertEqual(g.describe([]), {"n": 0})


if __name__ == "__main__":
    unittest.main()
