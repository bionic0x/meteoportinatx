import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_gfs_native_radiation import validate, url, hourly_difference

class NativeTests(unittest.TestCase):
    def meta(self, **kw):
        return dict(discipline=0,parameterCategory=5,parameterNumber=3,centre="kwbc",
                    typeOfLevel="surface",dataDate=20261218,dataTime=600,stepType="avg",
                    stepUnits=1,startStep=6,endStep=9,units="W m**-2")|kw
    def test_native_average(self):
        self.assertEqual(validate(self.meta(),9),("DLWRF",6))
    def test_wrong_cycle(self):
        with self.assertRaises(ValueError):
            validate(self.meta(dataTime=1200),9)
    def test_instant(self):
        with self.assertRaises(ValueError):
            validate(self.meta(stepType="instant"),9)
    def test_top(self):
        with self.assertRaises(ValueError):
            validate(self.meta(typeOfLevel="nominalTop"),9)
    def test_units(self):
        with self.assertRaises(ValueError):
            validate(self.meta(units="J m**-2"),9)
    def test_url(self):
        self.assertIn("var_DLWRF=on",url(9))
        with self.assertRaises(ValueError):
            url(240)

    def flux(self, end, value, **kw):
        return dict(field="DLWRF",cycle_utc="2026-12-18T06:00:00+00:00",
                    native_lat=42.5,native_lon=2.0,interval_start_utc="2026-12-18T12:00:00+00:00",
                    interval_end_utc=f"2026-12-18T{end:02d}:00:00+00:00",mean_w_m2=value,
                    metadata=self.meta())|kw
    def test_nested_average(self):
        self.assertEqual(hourly_difference(self.flux(15,240),self.flux(16,250))["mean_w_m2"],280)
    def test_nested_gap(self):
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(15,240),self.flux(18,250))
    def test_nested_cell(self):
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(15,240),self.flux(16,250,native_lat=42.75))
    def test_negative_residual(self):
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(15,240),self.flux(16,100))
    def test_nested_origin(self):
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(15,240),self.flux(16,250,interval_start_utc="2026-12-18T13:00:00+00:00"))

    def test_packing_compatible_negative_not_scalar(self):
        p={"type":"grid_simple","packingError":0.01}
        a=self.flux(17,159.08,packing=p)
        b=self.flux(18,132.56,packing=p)
        r=hourly_difference(a,b)
        self.assertIsNone(r["mean_w_m2"])
        self.assertFalse(r["usable_as_scalar"])
        self.assertAlmostEqual(r["raw_residual_w_m2"],-0.04)
        self.assertEqual(r["packing_bounds_w_m2"][0],0)
        self.assertAlmostEqual(r["packing_bounds_w_m2"][1],0.07)
    def test_packing_impossible_negative(self):
        p={"type":"grid_simple","packingError":0.01}
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(17,160,packing=p),self.flux(18,100,packing=p))
    def test_unknown_packing_does_not_rescue_negative(self):
        with self.assertRaises(ValueError):
            hourly_difference(self.flux(17,159.08,packing={"type":"grid_complex","packingError":1}),
                              self.flux(18,132.56,packing={"type":"grid_complex","packingError":1}))
    def test_72h_url(self):
        self.assertIn("f072",url(72))
        with self.assertRaises(ValueError):
            url(73)
