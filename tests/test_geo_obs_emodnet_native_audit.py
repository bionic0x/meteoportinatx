"""Synthetic GeoTIFF fixtures; no network or real marine data."""
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_emodnet_native_audit as m  # noqa: E402


@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("numpy", "rasterio")), "optional raster libs")
class NativeTests(unittest.TestCase):
    def fixture(self, *, west=None, step=None, crs="EPSG:4326", all_land=False):
        import numpy as np
        from rasterio.io import MemoryFile
        from rasterio.transform import from_origin

        w, s, e, n = m.BOX
        step = m.STEP if step is None else step
        west = w + .0002 if west is None else west
        width, height = round((e-w)/step), round((n-s)/step)
        a = np.full((height, width), 2 if all_land else -20, dtype="float32")
        a[0, 0] = -9999
        a[0, 1] = 0
        a[0, 2] = np.nan
        with MemoryFile() as mem:
            with mem.open(driver="GTiff", width=width, height=height, count=1,
                          dtype="float32", crs=crs, transform=from_origin(west, n, step, step),
                          nodata=-9999) as ds:
                ds.write(a, 1)
                ds.update_tags(AREA_OR_POINT="Area")
            return mem.read()

    def plan(self, raw):
        meta, terms = b"synthetic metadata", b"synthetic terms"
        return dict(raster_sha256=m.digest(raw), metadata_sha256=m.digest(meta),
                    terms_sha256=m.digest(terms), coverage_id="emodnet__mean",
                    product_version="synthetic", vertical_datum="LAT", units="m",
                    sign_convention="negative_below_datum", private_acquisition_authorized=True,
                    source_url="https://ows.emodnet-bathymetry.eu/wcs?synthetic",
                    permission_reference="synthetic-only"), meta, terms

    def test_native_geometry_not_reconstructed(self):
        raw = self.fixture()
        r = m.inspect(raw)
        self.assertAlmostEqual(r["actual_bounds_wsen"][0], m.BOX[0]+.0002)
        self.assertAlmostEqual(r["affine_gdal_corner"][0], m.BOX[0]+.0002)
        self.assertEqual(r["invalid_cells"], 2)
        self.assertEqual(r["nonnegative_cells"], 1)
        self.assertEqual(r["below_datum_cells"], r["width"]*r["height"]-3)
        self.assertEqual(r["minimum_signed_value_m_under_attestation"], -20)
        self.assertEqual(r["sha256_subset"], m.digest(raw))

    def test_wrong_grid_crs_or_extent(self):
        for raw in (self.fixture(step=.002), self.fixture(crs="EPSG:3857"),
                    self.fixture(west=1.5)):
            with self.assertRaises(ValueError):
                m.inspect(raw)

    def test_attestation_and_hash(self):
        raw = self.fixture()
        plan, meta, terms = self.plan(raw)
        r = m.audit(plan, raw, meta, terms)
        self.assertEqual(r["status"], "GEOMETRY_DIAGNOSTIC_ONLY")
        self.assertFalse(r["operational"])
        self.assertFalse(r["restoration_verified"])
        self.assertIsNone(r["water_depth_at_valid_time"])
        copy = dict(r)
        h = copy.pop("sha256_receipt")
        self.assertEqual(h, m.digest(m.canonical(copy)))
        for key, value in (("vertical_datum", "UNKNOWN"), ("private_acquisition_authorized", False),
                           ("raster_sha256", "0"*64), ("units", "ft")):
            r = m.audit({**plan, key: value}, raw, meta, terms)
            self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(m.audit(plan, raw, meta+b"x", terms)["status"], "UNKNOWN")

    def test_no_negative_cells(self):
        raw = self.fixture(all_land=True)
        plan, meta, terms = self.plan(raw)
        r = m.audit(plan, raw, meta, terms)
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertEqual(r["diagnostic"]["below_datum_cells"], 0)
        self.assertIsNone(r["diagnostic"]["minimum_signed_value_m_under_attestation"])


if __name__ == "__main__":
    unittest.main()
