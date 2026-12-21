import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nexus_grib_packing import (Accumulation, Packing, accumulation_difference,
                                cloud_fraction, from_grib, water_mass)

try:
    import eccodes as e
except ImportError:
    e = None


def packing(kind="grid_ccsds", bits=12, binary=0, decimal=1, ref=0., unit="kg m**-2"):
    return Packing(kind, 42 if kind == "grid_ccsds" else 0,
                   bits, binary, decimal, ref, unit)


def accum(value, pack, end, start=0, identity=("IFS", "2026-12-19T00Z", "tp/sfc",
                                               "control", "grid/cell", "sum")):
    return Accumulation(identity, start, end, "accum", value, pack)


class PackingTests(unittest.TestCase):
    def test_templates_and_scales(self):
        for kind in ("grid_simple", "grid_ccsds"):
            p = packing(kind, binary=-2, decimal=1)
            self.assertAlmostEqual(p.step(), .025)
            self.assertEqual(p.metadata()["packingType"], kind)
        with self.assertRaises(ValueError):
            Packing("grid_ccsds", 0, 12, 0, 1, 0., "m")

    def test_constant_coded(self):
        p = packing(bits=0, binary=12, decimal=2, ref=125.)
        self.assertEqual(p.step(), 0.)
        self.assertEqual(p.constant_value(), 1.25)
        self.assertTrue(p.metadata()["constant_coded"])
        self.assertEqual(packing(bits=0).constant_value(), 0.)

    def test_cloud_and_water_normalization(self):
        self.assertEqual(cloud_fraction(.75, "1"), .75)
        self.assertEqual(cloud_fraction(75, "%"), .75)
        self.assertAlmostEqual(water_mass(.012, "m"), 12.)
        self.assertEqual(water_mass(12, "kg m**-2"), 12.)
        for value, unit in [(75, "1"), (101, "%"), (.75, "?"), (float("nan"), "1")]:
            with self.assertRaises(ValueError):
                cloud_fraction(value, unit)

    def test_symmetric_different_steps_and_units(self):
        a = accum(.012, packing(binary=0, decimal=5, unit="m"), 3600)
        b = accum(11.98, packing(binary=2, decimal=1), 7200)
        r = accumulation_difference(a, b)
        self.assertAlmostEqual(r["previous_quantization_step_kg_m2"], .01)
        self.assertAlmostEqual(r["current_quantization_step_kg_m2"], .4)
        self.assertAlmostEqual(r["half_step_sum_kg_m2"], .205)
        self.assertAlmostEqual(r["raw_delta_kg_m2"], -.02)
        self.assertEqual(r["status"], "NEGATIVE_WITHIN_HALF_STEPS_UNVERIFIED")
        self.assertFalse(r["correction_applied"])
        c = accum(11.7, packing(binary=2, decimal=1), 7200)
        self.assertEqual(accumulation_difference(a, c)["status"], "NEGATIVE_REQUIRES_REVIEW")

    def test_constant_negative_requires_review(self):
        a = accum(1., packing(bits=0, ref=10.), 3600)
        b = accum(.99, packing(), 7200)
        self.assertEqual(accumulation_difference(a, b)["status"], "NEGATIVE_REQUIRES_REVIEW")

    def test_reset_and_identity_rejected(self):
        a = accum(12., packing(), 3600)
        for b in (accum(1., packing(), 7200, start=3600),
                  accum(1., packing(), 3600),
                  accum(1., packing(), 7200, identity=("GFS","cycle","tp","control","cell","sum"))):
            with self.assertRaises(ValueError):
                accumulation_difference(a, b)
        with self.assertRaises(ValueError):
            Accumulation(a.identity, 0, 3600, "avg", 1., packing())

    def test_bad_numeric(self):
        for bits in (-1, 256, True):
            with self.assertRaises(ValueError):
                packing(bits=bits)
        with self.assertRaises(ValueError):
            packing(binary=32767).step()
        with self.assertRaises(ValueError):
            packing(binary=-32767).step()

    def test_real_ccsds_roundtrip(self):
        if e is None:
            if os.environ.get("NEXUS_REQUIRE_CCSDS") == "1":
                self.fail("ecCodes required in dedicated CI")
            self.skipTest("ecCodes not installed")
        # A nonconstant field forces actual CCSDS encode/decode; header-only
        # checks and constant messages cannot demonstrate decoder capability.
        for kind in ("grid_simple", "grid_ccsds"):
            gid = e.codes_grib_new_from_samples("regular_ll_sfc_grib2")
            try:
                n = e.codes_get_size(gid, "values")
                self.assertGreater(n, 1)
                e.codes_set(gid, "packingType", kind)
                e.codes_set(gid, "bitsPerValue", 16)
                original = [270. + (i % 7) * .125 for i in range(n)]
                e.codes_set_values(gid, original)
                raw = e.codes_get_message(gid)
            finally:
                e.codes_release(gid)
            decoded = e.codes_new_from_message(raw)
            try:
                p = from_grib(decoded, e)
                self.assertEqual(p.packing_type, kind)
                self.assertGreater(p.bits, 0)
                values = e.codes_get_values(decoded)
                self.assertEqual(len(values), n)
                self.assertLessEqual(max(abs(float(v)-x) for v,x in zip(values,original)), p.step()/2 + 1e-6)
            finally:
                e.codes_release(decoded)
        gid = e.codes_grib_new_from_samples("regular_ll_sfc_grib2")
        try:
            e.codes_set(gid, "packingType", "grid_ccsds")
            n = e.codes_get_size(gid, "values")
            e.codes_set_values(gid, [0.] * n)
            raw = e.codes_get_message(gid)
        finally:
            e.codes_release(gid)
        decoded = e.codes_new_from_message(raw)
        try:
            p = from_grib(decoded, e)
            self.assertEqual(p.bits, 0)
            self.assertEqual(p.step(), 0.)
            self.assertEqual(p.constant_value(), 0.)
            self.assertTrue(all(v == 0 for v in e.codes_get_values(decoded)))
        finally:
            e.codes_release(decoded)
