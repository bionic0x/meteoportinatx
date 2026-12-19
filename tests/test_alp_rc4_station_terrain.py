import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_station_terrain as t


class StationTerrainTests(unittest.TestCase):
    def test_exact_station_separate_from_dem_and_review(self):
        station = {"elevation_m": 1096, "lat": 42.38603, "lon": 1.86639}
        row = t.assessment(station, 1100., -115.)
        self.assertEqual(row["dem_minus_station_m"], 4.)
        self.assertEqual(row["station"], station)
        self.assertEqual(row["state"], "SAMPLED_PENDING_REVIEW")
        self.assertFalse(row["approved_for_m2"])
        self.assertEqual(t.assessment(station, 1200., -115.)["state"], "ALTITUDE_REVIEW_REQUIRED")

    def test_unknown_not_zero(self):
        for z, tpi in ((None, 0), (1100, None), (float("nan"), 0)):
            row = t.assessment({"elevation_m": 1096}, z, tpi)
            self.assertEqual(row["state"], "UNKNOWN")
            self.assertIsNone(row["tpi_1000m_m"])

    def test_grid_identity(self):
        tr = SimpleNamespace(a=30., e=-30., b=0., d=0.)
        a = SimpleNamespace(crs="EPSG:32631", count=1, shape=(5, 5), transform=tr)
        t.verify_grid(a, a)
        for changed in ({"shape": (4, 5)}, {"crs": "EPSG:4326"},
                        {"transform": SimpleNamespace(a=90., e=-90., b=0., d=0.)}):
            b = SimpleNamespace(**{**vars(a), **changed})
            with self.assertRaises(ValueError):
                t.verify_grid(a, b)

    def test_containing_cell_not_nearest_named_point(self):
        class Raster:
            bounds = SimpleNamespace(left=0, right=30, bottom=0, top=30)

            def sample(self, positions, masked):
                self.positions = positions
                return iter([[12.5]])

        r = Raster()
        self.assertEqual(t.sample(r, 10., 20.), 12.5)
        self.assertEqual(r.positions, [(10., 20.)])
        self.assertIsNone(t.sample(r, 40., 20.))
