"""Offline regression and optional original KNMI table replay."""
import importlib.util
import os
from pathlib import Path
import unittest
import tempfile
try:
    import numpy as np
    import requests  # noqa: F401
    import scipy  # noqa: F401
except ImportError as exc:
    raise unittest.SkipTest("SAR research dependencies: sar-research-tests.yml") from exc

spec = importlib.util.spec_from_file_location(
    "sar_core_cmod7", Path(__file__).resolve().parents[1] / "scripts" / "sar_core_cmod7.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class TestCMOD7(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s, a, i = np.ogrid[0:250, 0:73, 0:51]
        cls.table = 1.0 + s * 0.1 + a * 0.02 + i * 0.003

    def test_nodes(self):
        np.testing.assert_allclose(m.forward(self.table, [0.2, 50], [0, 180], [16, 66]),
                                   [self.table[0, 0, 0], self.table[-1, -1, -1]], rtol=0, atol=1e-12)

    def test_trilinear(self):
        expected = 1 + 10.5 * 0.1 + 20.5 * 0.02 + 30.5 * 0.003
        self.assertAlmostEqual(float(m.forward(self.table, 2.3, 51.25, 46.5)), expected, places=12)

    def test_no_extrapolation(self):
        got = m.forward(self.table, [0, 50.1, 5, 5, 5, 5, np.nan],
                        [0, 0, -0.1, 180.1, 0, 0, 0], [45, 45, 45, 45, 15, 67, 45])
        self.assertTrue(np.isnan(got).all())

    def test_invalid_table(self):
        with self.assertRaises(ValueError):
            m.forward(np.ones((2, 2, 2)), 5, 0, 45)
        t = self.table.copy()
        t[0, 0, 0] = 0
        with self.assertRaises(ValueError):
            m.forward(t, 5, 0, 45)

    def test_directions(self):
        s, a, b = m.direction_scenarios([0, 1, 0, -1], [1, 0, -1, 0], 0)
        np.testing.assert_array_equal(s, [1, 1, 1, 1])
        np.testing.assert_array_equal(a, [0, 90, 180, 90])
        np.testing.assert_array_equal(b, [180, 90, 0, 90])

    def test_linear_aggregation(self):
        r = m.aggregate_db(np.array([1., 9., 100., np.nan]),
                           np.array([1., 1., 1., 1.]), np.array([True, True, False, True]))
        self.assertEqual(r['n'], 2)
        self.assertAlmostEqual(r['residual_db'], 10 * np.log10(5))

    def test_empty_support(self):
        self.assertEqual(m.aggregate_db(np.ones(1), np.ones(1), np.zeros(1, dtype=bool)),
                         {'n': 0, 'observed_db': None, 'modeled_db': None, 'residual_db': None})

    def test_wrong_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'fake.tar.gz'
            p.write_bytes(b'wrong original')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                m.load_table(p)

    @unittest.skipUnless(os.environ.get('CMOD7_ARCHIVE'), 'requires hash-pinned original archive')
    def test_original_nodes(self):
        t = m.load_table(Path(os.environ['CMOD7_ARCHIVE']))
        # Raw binary table values read directly with NumPy, without interpolation.
        expected = [0.12939603626728058, 0.05920932814478874,
                    0.02297244593501091, 0.007423591334372759, 0.019438112154603004]
        actual = m.forward(t, [0.2, 50, 8, 8, 8], [0, 180, 0, 90, 180], [16, 66, 45, 45, 45])
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-14)


if __name__ == '__main__':
    unittest.main()
