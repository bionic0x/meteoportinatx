import importlib.util
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nasa_surface_decode as d

FORMATS = all(importlib.util.find_spec(x) for x in ("numpy", "h5py", "pyhdf"))
RULE = {"min_native_pixels": 4, "min_fraction": 0.5, "min_stations_covered": 6,
        "reference_domain": "wfj"}
DOMAINS = {"wfj": {"center": [46.82962, 9.80934], "radius_m": 1500},
           "masella": {"ring": [(42.32, 1.89), (42.32, 1.92), (42.35, 1.92), (42.35, 1.89), (42.32, 1.89)]}}
CENTERS = ((46.82962, 9.80934), (42.33, 1.9))
FIRST = date(2014, 1, 24)
STRUCT = ('XDim=2400\n\t\tYDim=2400\n\t\tUpperLeftPointMtrs=(0.000000,5559752.598333)\n'
          '\t\tLowerRightMtrs=(1111950.519667,4447802.078667)\n\t\tProjection=GCTP_SNSOID\n'
          '\t\tProjParams=(6371007.181000,0,0,0,0,0,0,0,0,0,0,0,0)\n')
CORE = "".join(f'  OBJECT                 = {k}\n    NUM_VAL              = 1\n    VALUE                = "{v}"\n'
               f'  END_OBJECT             = {k}\n'
               for k, v in (("RANGEBEGINNINGDATE", "2014-01-24"), ("RANGEENDINGDATE", "2014-02-08")))


def raw_albedo(**change):
    px = {}
    for n in d.BANDS + d.BROAD:
        px |= {"Albedo_BSA_" + n: 600, "Albedo_WSA_" + n: 650, "BRDF_Albedo_Band_Mandatory_Quality_" + n: 0}
    for n in d.BANDS:
        px |= {"BRDF_Albedo_Band_Quality_" + n: 0, "BRDF_Albedo_ValidObs_" + n: 0b1000000000000101}
    px |= {"Snow_BRDF_Albedo": 1, "BRDF_Albedo_LandWaterType": 1, "BRDF_Albedo_LocalSolarNoon": 64,
           d.UNCERTAINTY: 120}
    return px | change


def albedo(**change):
    px = raw_albedo(**change)
    return d.albedo_pixel(px, px, FIRST)


class LstRules(unittest.TestCase):
    def test_scale_error_and_angle(self):
        p = d.lst_pixel(13500, 25, 0b1100000000000000, 81, 0)
        self.assertEqual(p["state"], "ACCEPTED")
        self.assertAlmostEqual(p["lst_k"], 270.0)
        self.assertAlmostEqual(p["lst_err_k"], 1.0)
        self.assertAlmostEqual(p["view_angle_deg"], 40.5)
        self.assertEqual(p["qc"]["lst_accuracy"], 3)

    def test_qc_bit_positions(self):
        for i, name in enumerate(("mandatory", "data_quality", "cloud", "iterations", "opacity", "mmd",
                                  "emissivity_accuracy", "lst_accuracy")):
            flags = d.lst_qc(2 << 2 * i)
            self.assertEqual({k for k, v in flags.items() if v}, {name})
            self.assertEqual(flags[name], 2)

    def test_absence_and_bad_qa_are_unknown_never_zero(self):
        good = (13500, 25, 0, 81, 0)
        for i, bad, why in ((0, 0, "LST_FILL_OR_RANGE"), (0, 7499, "LST_FILL_OR_RANGE"), (1, 0, "LST_ERR_MISSING"),
                            (3, 255, "VIEW_ANGLE_MISSING"), (2, 1, "MANDATORY_QA"), (2, 0b0100, "L1B_QUALITY"),
                            (2, 0b010000, "CLOUD_OR_NEAR_CLOUD"), (2, 0b100000, "CLOUD_OR_NEAR_CLOUD"),
                            (4, 1, "NOT_LAND"), (4, 2, "NOT_LAND")):
            args = list(good)
            args[i] = bad
            p = d.lst_pixel(*args)
            self.assertEqual((p["state"], p["reasons"], p["lst_k"], p["lst_err_k"]), ("UNKNOWN", [why], None, None))


class AlbedoRules(unittest.TestCase):
    def test_scale_window_days_and_snow(self):
        p = albedo()
        self.assertAlmostEqual(p["albedo"]["BSA_shortwave"], .6)
        self.assertAlmostEqual(p["albedo"]["WSA_Band1"], .65)
        self.assertEqual(p["valid_days"]["Band1"], ["2014-01-24", "2014-01-26", "2014-02-08"])
        self.assertEqual(p["snow_retrieval"], "SNOW")

    def test_quality_is_applied_per_band(self):
        p = albedo(BRDF_Albedo_Band_Mandatory_Quality_Band3=1, BRDF_Albedo_Band_Quality_Band5=2)
        self.assertEqual({k for k, v in p["albedo"].items() if v is None},
                         {"BSA_Band3", "WSA_Band3", "BSA_Band5", "WSA_Band5"})
        self.assertEqual(p["reasons"]["BSA_Band5"], "A2_NOT_FULL_INVERSION")
        self.assertEqual(p["state"], "ACCEPTED")
        for bad in ({"Albedo_WSA_shortwave": 32767}, {"BRDF_Albedo_Band_Mandatory_Quality_shortwave": 255},
                    {"BRDF_Albedo_LandWaterType": 5}, {"Albedo_BSA_shortwave": 1001}):
            self.assertEqual(albedo(**bad)["state"], "UNKNOWN", bad)

    def test_fills_do_not_become_zero(self):
        for value, label in ((255, "LAND_TYPE_FILL"), (3, "NOT_LAND")):
            p = albedo(BRDF_Albedo_LandWaterType=value)
            self.assertEqual((p["state"], p["reasons"]["WSA_shortwave"], p["land_water_type"]), ("UNKNOWN", label, value))
        rule = {"min_native_pixels": 1, "min_fraction": .5}
        self.assertEqual(d.summarize("ALBEDO", [albedo(), albedo(), p], rule)["land_water_type"], {"1": 2, "3": 1})
        p = albedo(BRDF_Albedo_ValidObs_Band2=0, Snow_BRDF_Albedo=255, BRDF_Albedo_LocalSolarNoon=255,
                   BRDF_Albedo_Uncertainty=32767, Albedo_BSA_Band1=0)
        self.assertIsNone(p["valid_days"]["Band2"])
        self.assertIsNone(p["solar_noon_zenith_deg"])
        self.assertIsNone(p["angular_sampling_index"])
        self.assertEqual(p["snow_retrieval"], "UNKNOWN")
        self.assertEqual(p["albedo"]["BSA_Band1"], 0.0)   # cero medido sí es un valor válido

    def test_real_sixteen_day_window(self):
        self.assertEqual(d.check_window("2014-01-24", "2014-02-08", "2014-02-01"), FIRST)
        for args in (("2014-01-24", "2014-02-07", "2014-02-01"), ("2014-01-24", "2014-02-08", "2014-01-31")):
            with self.assertRaises(ValueError):
                d.check_window(*args)
        self.assertEqual(d.odl(CORE, "RANGEENDINGDATE"), "2014-02-08")
        with self.assertRaises(ValueError):
            d.odl(CORE, "MISSING")


class Geometry(unittest.TestCase):
    def test_grid_contract(self):
        d.check_grid(STRUCT, 18, 4)
        for a, b in (("2400\n\t\tYDim", "1200\n\t\tYDim"), ("6371007.181", "6378137.000"),
                     ("GCTP_SNSOID", "GCTP_GEO"), ("5559752", "6671703")):
            with self.assertRaises(ValueError):
                d.check_grid(STRUCT.replace(a, b), 18, 4)

    def test_domain_cells(self):
        cell = (d.TILE_M / d.GRID)**2
        side = d.distance_m(42.335, 1.89, 42.335, 1.92) * d.distance_m(42.32, 1.9, 42.35, 1.9)
        for shape, area in ((DOMAINS["wfj"], 3.14159 * 1500**2), (DOMAINS["masella"], side)):
            cells = d.tile_cells(shape)
            self.assertEqual(len(cells), len(set(cells)))
            self.assertAlmostEqual(len(cells), area / cell, delta=5)
        for center in ([39.0, 1.4], [42.5, -.001], [50.0, 5.0]):
            with self.assertRaises(ValueError):
                d.tile_cells({"center": center, "radius_m": 1500})

    def test_concave_polygon(self):
        ring = [(0, 0), (0, 3), (3, 3), (3, 2), (1, 2), (1, 0), (0, 0)]
        self.assertTrue(d.contains({"ring": ring}, .5, .5) and d.contains({"ring": ring}, 2, 2.5))
        self.assertFalse(d.contains({"ring": ring}, 2, 1))


class Coverage(unittest.TestCase):
    good, bad = d.lst_pixel(13500, 25, 0, 81, 0), d.lst_pixel(0, 0, 2, 81, 0)

    def test_denominator_includes_missing(self):
        s = d.summarize("LST", [self.good] * 2 + [self.bad] * 3, RULE)
        self.assertEqual((s["accepted_fraction"], s["state"], s["values"]), (.4, "UNKNOWN", None))
        s = d.summarize("LST", [self.good] * 3 + [self.bad] * 3, RULE)
        self.assertEqual((s["state"], s["values"]["lst_k"]["n"]), ("DECODED", 3))
        s = d.summarize("LST", [self.good] * 3, RULE)
        self.assertEqual((s["accepted_fraction"], s["state"], s["support"], s["values"]),
                         (1, "UNKNOWN", "TOO_FEW_NATIVE_PIXELS", None))
        s = d.summarize("ALBEDO", [], RULE)
        self.assertEqual((s["state"], s["accepted_fraction"]), ("UNKNOWN", None))

    def cov(self, stations, ref=(1.0, 12)):
        """Cada dominio es (fracción admitida, píxeles nativos)."""
        rows = {"wfj": ref} | {f"s{i}": x for i, x in enumerate(stations)}
        return d.coverage({k: {"accepted_fraction": f, "support": "OK" if n >= RULE["min_native_pixels"]
                               else "TOO_FEW_NATIVE_PIXELS"} for k, (f, n) in rows.items()}, RULE)

    def test_five_full_and_four_empty_stations_do_not_pass(self):
        r = self.cov([(1, 10)] * 5 + [(0, 10)] * 4)
        self.assertGreater(r["stations_mean_fraction"], .5)   # la media sola lo aprobaba
        self.assertEqual((r["stations_covered"], r["passed"]), (5, False))

    def test_three_pixels_cannot_tilt_the_mean(self):
        # Seis cubiertas y dos vacías: media 0,48 sin la pequeña y 0,54 con ella.
        big = [(.64, 10)] * 6 + [(0, 10)] * 2
        r = self.cov([*big, (1, 3)])
        self.assertAlmostEqual(r["stations_mean_fraction"], .48)
        self.assertEqual((r["stations_seen"], r["stations_not_seen"], r["passed"]), (8, ["s8"], False))
        self.assertGreater((.48 * 8 + 1) / 9, .5)
        # Tampoco puede ser la sexta cubierta.
        r = self.cov([(1, 10)] * 5 + [(1, 3)] + [(.4, 10)] * 3)
        self.assertEqual((r["stations_covered"], r["passed"]), (5, False))

    def test_rule(self):
        six = [(1, 4)] * 6 + [(0, 0)] * 3
        self.assertTrue(self.cov(six)["passed"])
        self.assertTrue(self.cov(six, (.5, 4))["passed"])
        self.assertTrue(self.cov([(.5, 4)] * 9)["passed"])
        for stations, ref in ((six, (.49, 12)), (six, (1, 3)), ([(.5, 9)] * 6 + [(.4, 9)] * 3, (1, 12)),
                              ([(1, 3)] * 9, (1, 12)), ([], (1, 12))):
            self.assertFalse(self.cov(stations, ref)["passed"], (stations, ref))

    def test_attribute_mismatch_fails_and_absence_is_reported(self):
        self.assertEqual(d.check_attrs("LST", {"scale_factor": [.02], "_FillValue": 0}, d.LST_LAYERS["LST"]), [])
        self.assertEqual(len(d.check_attrs("LST", {}, d.LST_LAYERS["LST"])), 2)
        for attrs in ({"scale_factor": .01}, {"_FillValue": 1}, {"add_offset": 5}):
            with self.assertRaises(ValueError):
                d.check_attrs("LST", attrs, d.LST_LAYERS["LST"])


class Formats(unittest.TestCase):
    """Archivos sintéticos reales (HDF5 y HDF4), con valores inventados."""

    def setUp(self):
        if not FORMATS:
            if os.environ.get("METEO_REQUIRE_SURFACE_FORMATS") == "1":
                self.fail("numpy, h5py and pyhdf required")
            self.skipTest("numpy/h5py/pyhdf not installed")

    def swath(self, path, scale=.02, extra=None):
        import h5py
        import numpy as np
        lat, lon = (np.zeros((20, 20), "f4") - 999 for _ in range(2))
        for i, (y, x) in enumerate(CENTERS):
            for k in range(8):
                lat[i, k], lon[i, k] = y + .001 * k, x
        with h5py.File(path, "w") as f:
            g = f.create_group("VIIRS_Swath_LSTE/Data Fields")
            for name, value, kind in (("LST", 13500, "u2"), ("LST_err", 25, "u1"), ("QC", 0, "u2"),
                                      ("View_angle", 81, "u1"), ("oceanpix", 0, "u1")):
                g[name] = np.full((20, 20), value, kind)
            g["LST"].attrs["scale_factor"], g["LST"].attrs["_FillValue"] = [scale], [0]
            g["LST"][1, :5] = 0
            f["VIIRS_Swath_LSTE/Geolocation Fields/latitude"] = lat
            f["VIIRS_Swath_LSTE/Geolocation Fields/longitude"] = lon
            if extra:
                f[extra] = lat

    def test_vnp21_like_hdf5(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.nc"
            self.swath(path)
            r = d.decode_lst(path, DOMAINS, RULE)
            self.assertEqual(r["domains"]["wfj"]["values"]["lst_k"], {"n": 8, "min": 270, "median": 270, "max": 270})
            self.assertEqual((r["domains"]["masella"]["accepted_pixels"], r["domains"]["masella"]["values"]), (3, None))
            self.assertFalse(r["coverage"]["passed"])
            self.swath(path, scale=.1)
            with self.assertRaises(ValueError):
                d.decode_lst(path, DOMAINS, RULE)
            self.swath(path, extra="other/latitude")
            with self.assertRaises(ValueError):
                d.decode_lst(path, DOMAINS, RULE)

    def hdf4(self, path, names, core=CORE):
        import numpy as np
        from pyhdf.SD import SD, SDC
        px = raw_albedo()
        f = SD(str(path), SDC.WRITE | SDC.CREATE)
        f.attr("StructMetadata.0").set(SDC.CHAR, STRUCT)
        f.attr("CoreMetadata.0").set(SDC.CHAR, core)
        for name in names:
            wide = "ValidObs" in name or name == d.UNCERTAINTY
            kind, code = (("i2", SDC.INT16) if name.startswith("Albedo_") else ("u2", SDC.UINT16) if wide
                          else ("u1", SDC.UINT8))
            s = f.create(name, code, (2400, 2400))
            data = np.full((2400, 2400), px[name], kind)
            if name == "Albedo_WSA_shortwave":
                for r, c in d.tile_cells(DOMAINS["masella"]):
                    data[r, c] = 32767
            if name.startswith("Albedo_"):
                s.attr("scale_factor").set(SDC.FLOAT64, .001)
                s.attr("_FillValue").set(SDC.INT16, 32767)
            s[:] = data
            s.endaccess()
        f.end()

    def test_mcd43_like_hdf4(self):
        a3 = [k for k in raw_albedo() if k.startswith(("Albedo_", "BRDF_Albedo_Band_Mandatory"))]
        a2 = [k for k in raw_albedo() if k not in a3]
        with tempfile.TemporaryDirectory() as tmp:
            p3, p2, other = (Path(tmp) / x for x in ("a3.hdf", "a2.hdf", "b2.hdf"))
            self.hdf4(p3, a3)
            self.hdf4(p2, a2)
            r = d.decode_albedo(p3, p2, "2014-02-01", DOMAINS, RULE)
            self.assertAlmostEqual(r["domains"]["wfj"]["values"]["WSA_shortwave"]["median"], .65)
            self.assertEqual(r["domains"]["wfj"]["valid_days_by_band"]["Band1"]["median"], 3)
            self.assertEqual((r["domains"]["masella"]["state"], r["domains"]["masella"]["values"]), ("UNKNOWN", None))
            self.assertEqual((r["time_support"]["begin"], r["time_support"]["end"]), ("2014-01-24", "2014-02-08"))
            self.hdf4(other, a2, CORE.replace("01-24", "01-25"))
            with self.assertRaises(ValueError):
                d.decode_albedo(p3, other, "2014-02-01", DOMAINS, RULE)


if __name__ == "__main__":
    unittest.main()
