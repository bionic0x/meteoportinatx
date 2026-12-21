"""Synthetic DTM 2024 contract tests; no real source requests."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_emodnet_erddap_probe as m  # noqa: E402


def metadata():
    rows = [["variable", v, "", ""] for v in m.VARS]
    attrs = {
        ("NC_GLOBAL", "references"): m.DOI,
        ("NC_GLOBAL", "grid_mapping_epsg_code"): "EPSG:4326",
        ("NC_GLOBAL", "license"): "The data may be used and redistributed for free",
        ("NC_GLOBAL", "geospatial_lat_resolution"): str(m.STEP),
        ("NC_GLOBAL", "geospatial_lon_resolution"): str(m.STEP),
        ("elevation", "long_name"): "Elevation relative to Lowest Astronomical Tide datum",
        ("elevation", "comment"): "negative values for bathymetric depths",
        ("elevation", "units"): "m",
        ("latitude", "units"): "degrees_north",
        ("longitude", "units"): "degrees_east",
        ("interpolation_flag", "flag_meaning"): "not_interpolated interpolated",
    }
    rows += [["attribute", v, a, value] for (v, a), value in attrs.items()]
    return {"table": {"columnNames": ["Row Type", "Variable Name", "Attribute Name", "Value"],
                      "rows": rows}}


class ContractTests(unittest.TestCase):
    def test_metadata_and_exact_selection(self):
        raw = json.dumps(metadata()).encode()
        self.assertEqual(m.check_metadata(raw)["vertical_datum"], "LAT")
        from urllib.parse import unquote
        url = unquote(m.data_url())
        self.assertIn("bathymetry_dtm_2024.nc?", url)
        for v in m.VARS:
            self.assertIn(v + "[23098:1:23250][35923:1:36133]", url)

    def test_reject_wrong_datum_and_license(self):
        for attr, value in (("long_name", "MSL"), ("license", "restricted"),
                            ("references", "other DOI")):
            fixture = metadata()
            for row in fixture["table"]["rows"]:
                if row[2] == attr:
                    row[3] = value
            with self.assertRaises(ValueError):
                m.check_metadata(json.dumps(fixture).encode())

    def test_failure_retains_original_and_stops(self):
        calls = []
        def fetch(url):
            calls.append(url)
            return b"not metadata"
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "new"
            report = m.run(out, b"synthetic terms", "synthetic-only", fetch=fetch)
            self.assertEqual(calls, [m.INFO])
            self.assertEqual(report["status"], "UNKNOWN")
            self.assertEqual((out / "catalogue.json").read_bytes(), b"not metadata")
            self.assertFalse((out / "subset.nc").exists())
            saved = json.loads((out / "receipt.json").read_bytes())
            h = saved.pop("sha256_receipt")
            self.assertEqual(h, m.sha(m.canonical(saved)))


@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("numpy", "xarray", "scipy")), "optional data libs")
class GridTests(unittest.TestCase):
    def fixture(self):
        import numpy as np
        import xarray as xr
        lat = 15 + m.STEP/2 + np.arange(m.LAT[0], m.LAT[1]+1)*m.STEP
        lon = -36 + m.STEP/2 + np.arange(m.LON[0], m.LON[1]+1)*m.STEP
        dims = ("latitude", "longitude")
        shape = (len(lat), len(lon))
        def field(value, attrs=None):
            return (dims, np.full(shape, value, dtype=float), attrs or {})
        ds = xr.Dataset({
            "elevation": field(-20, {"units": "m", "long_name": "Elevation relative to Lowest Astronomical Tide datum"}),
            "value_count": field(3), "cdi_index": field(1), "interpolation_flag": field(0),
            "stdev": field(1, {"units": "m"}), "elevation_min": field(-22, {"units": "m"}),
            "elevation_max": field(-18, {"units": "m"})}, coords={"latitude": lat, "longitude": lon})
        ds.elevation.values[0, 0] = np.nan
        ds.elevation.values[0, 1] = 0
        ds.interpolation_flag.values[0, 2:4] = [1, np.nan]
        ds.value_count.values[0, 4] = 0
        ds.cdi_index.values[0, 5] = np.nan
        ds.stdev.values[0, 6] = -1
        ds.elevation_min.values[0, 7] = -15
        return ds

    def test_counts_and_no_false_wet_mask(self):
        ds = self.fixture()
        r = m.inspect(ds)
        self.assertEqual(r["grid_shape"], [153, 211])
        self.assertEqual(r["cells"], 32283)
        self.assertEqual(r["invalid_elevation_cells"], 1)
        self.assertEqual(r["nonnegative_cells"], 1)
        self.assertEqual(r["below_lat_interpolated"], 1)
        self.assertEqual(r["below_lat_flag_unknown"], 1)
        self.assertEqual(r["quality_candidate_cells"], 32275)
        self.assertFalse(r["cdi_mapping_resolved"])

    def test_exact_native_coordinates_and_variables(self):
        ds = self.fixture()
        with self.assertRaises(ValueError):
            m.inspect(ds.assign_coords(longitude=ds.longitude + .0001))
        with self.assertRaises(ValueError):
            m.inspect(ds.drop_vars("cdi_index"))

    def test_private_mock_capture_hashes(self):
        ds = self.fixture()
        raw = bytes(ds.to_netcdf(engine="scipy"))
        meta = json.dumps(metadata()).encode()
        calls = []
        def fetch(url):
            calls.append(url)
            return meta if url == m.INFO else raw
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "new"
            r = m.run(out, b"synthetic terms", "synthetic-only", fetch=fetch)
            self.assertEqual(calls, [m.INFO, m.data_url()])
            self.assertEqual(r["status"], "QUALITY_DIAGNOSTIC_ONLY")
            self.assertEqual(r["assets"][1]["sha256"], m.sha(raw))
            self.assertEqual((out / "subset.nc").read_bytes(), raw)
            self.assertFalse(r["operational"])
            self.assertFalse(r["restoration_verified"])
            self.assertIsNone(r["water_depth_at_valid_time"])


if __name__ == "__main__":
    unittest.main()
