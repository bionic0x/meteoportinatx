import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_h10_p6_phase_volume import geometry,build,ICE_DENSITY


class PhaseVolume(unittest.TestCase):
    def test_dry_both_hypotheses_identical(self):
        r=geometry(100.,100.,0.,250.)
        self.assertAlmostEqual(r["pore_fill"]["depth_m"],.4)
        self.assertEqual(r["pore_fill"],r["additive_liquid_volume"])
        self.assertAlmostEqual(r["pore_fill"]["bulk_density_kg_m3"],250.)
        self.assertIsNone(r["actual_depth_m"])
    def test_wet_filling_conserves_material_and_air_volume(self):
        r=geometry(100.,98.,2.,250.)
        self.assertAlmostEqual(r["minimum_material_depth_m"],98/917+2/1000)
        self.assertAlmostEqual(r["pore_fill"]["depth_m"],98/250)
        self.assertAlmostEqual(r["additive_liquid_volume"]["depth_m"],98/250+2/1000)
        for k in ("pore_fill","additive_liquid_volume"):
            s=r[k]
            self.assertAlmostEqual(s["depth_m"],r["minimum_material_depth_m"]+s["air_volume_m"])
            self.assertAlmostEqual(s["depth_m"]*s["bulk_density_kg_m3"],100.)
    def test_saturated_framework_rejects_fixed_pore_fill(self):
        r=geometry(100.,98.,2.,ICE_DENSITY)
        self.assertEqual(r["pore_fill"]["status"],"UNKNOWN_PORE_CAPACITY_EXCEEDED")
        self.assertIsNone(r["pore_fill"]["depth_m"])
        self.assertAlmostEqual(r["additive_liquid_volume"]["air_volume_m"],0.)
    def test_invalid_phases(self):
        for v in ((100,90,0,250),(100,101,-1,250),(100,100,0,918),
                  (100,0,100,250),(float("nan"),100,0,250)):
            with self.assertRaises(ValueError):
                geometry(*v)
    def test_invalid_receipt(self):
        with self.assertRaises(ValueError):
            build({})


    @staticmethod
    def synthetic_receipt():
        # This is a contract fixture, not an actual archive or a weather replay.
        choices = {"L" + str(i): {} for i in range(1, 10)}
        modes = ("omit_non_snow", "assume_liquid_at_0c")
        def run(mode, dt, trajectory=None):
            snapshots = []
            for hour in range(3, 73, 3):
                wet = mode == modes[1] and hour % 6 == 0
                liquid = 2. if wet else 0.
                snapshots.append({"elapsed_seconds": hour * 3600,
                                  "swe": 100., "ice": 100. - liquid,
                                  "liquid": liquid,
                                  "bulk_temp_c": 0. if wet else -5.})
            result = {"mode": mode, "dt_seconds": dt, "complete": True,
                      "elapsed_seconds": 72 * 3600, "termination": "COMPLETE",
                      "snapshots": snapshots}
            if trajectory is not None:
                result["trajectory"] = trajectory
            return result
        return {"schema": "alp-h10-ifs72-precipitation-snow-replay/1",
                "operational": False, "calibrated": False,
                "cycle_utc": "2026-12-18T06:00:00Z",
                "native_cell": [42.5, 2.],
                "fresh_atmosphere_fields": 125,
                "fresh_radiation_fields": 48,
                "fresh_precipitation_fields": 50,
                "restored_archives": [{"readback_verified": True} for _ in range(5)],
                "trajectories": choices,
                "runs": [run(mode, dt, name) for name in choices
                         for mode in modes for dt in (300, 120)],
                "zero_precipitation_controls": [run(modes[0], dt) for dt in (300, 120)],
                "execution_acceptance": {"complete_trials": 36, "trials": 36,
                                         "complete_controls": 2, "controls": 2,
                                         "status": "PASS"}}

    def test_complete_receipt_matrix_and_volume_closure(self):
        r = build(self.synthetic_receipt())
        self.assertEqual(r["snapshot_count"], 912)
        self.assertEqual(r["wet_snapshot_count"], 216)
        self.assertEqual(r["geometry_rows"], 4560)
        self.assertEqual(len(r["rows"]), 4560)
        self.assertEqual(r["unsupported_pore_fill_cases"], 0)
        keys = {(x["trajectory"], x["mode"], x["dt_seconds"], x["elapsed_seconds"],
                 x["ice_framework_density_kg_m3"]) for x in r["rows"]}
        self.assertEqual(len(keys), 4560)
        self.assertIsNone(r["actual_depth_m"])
        for x in r["rows"]:
            for name in ("pore_fill", "additive_liquid_volume"):
                g = x[name]
                self.assertEqual(g["status"], "CONDITIONAL")
                self.assertAlmostEqual(g["depth_m"],
                    x["ice"] / 917. + x["liquid"] / 1000. + g["air_volume_m"])
                self.assertAlmostEqual(g["depth_m"] * g["bulk_density_kg_m3"], x["swe"])

    def test_full_receipt_rejects_mutations(self):
        raw = self.synthetic_receipt()
        raw["runs"][0]["snapshots"][0]["elapsed_seconds"] = 1
        with self.assertRaises(ValueError):
            build(raw)
        raw = self.synthetic_receipt()
        raw["runs"][0]["snapshots"][0]["liquid"] = 2.
        with self.assertRaises(ValueError):
            build(raw)
        raw = self.synthetic_receipt()
        raw["restored_archives"][0]["readback_verified"] = False
        with self.assertRaises(ValueError):
            build(raw)
        raw = self.synthetic_receipt()
        raw["runs"][0]["complete"] = False
        with self.assertRaises(ValueError):
            build(raw)
        raw = self.synthetic_receipt()
        raw["runs"][1] = raw["runs"][0]
        with self.assertRaises(ArithmeticError):
            build(raw)

    def test_exact_pore_saturation_and_dry_zero_porosity(self):
        ice = 50.
        water = 1000. * (ice / 500. - ice / ICE_DENSITY)
        r = geometry(ice + water, ice, water, 500.)
        self.assertEqual(r["pore_fill"]["status"], "CONDITIONAL")
        self.assertAlmostEqual(r["pore_fill"]["air_volume_m"], 0.)
        self.assertAlmostEqual(r["nominal_pore_saturation"], 1.)
        dry = geometry(ice, ice, 0., ICE_DENSITY)
        self.assertEqual(dry["pore_fill"]["status"], "CONDITIONAL")
        self.assertAlmostEqual(dry["pore_fill"]["air_volume_m"], 0.)
        self.assertIsNone(dry["nominal_pore_saturation"])
