"""Mass balance and fail-closed shared-network tests for AX-E4d."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_manto as am  # noqa: E402


class AxPack(unittest.TestCase):
    def setUp(self):
        start = datetime(2026, 12, 17, tzinfo=timezone.utc)
        self.times = [(start + timedelta(hours=i)).isoformat() for i in range(72)]
        self.p = am.gs.SUPUESTOS["central"]
        self.c = am.config_checked(am.DEMO)

    def asset(self, ident, wind=2):
        return {"id": ident, "rad21dic": 2, "tw_by_model_c": {"m": [-8] * 72},
                "meteo_by_model": {"m": {"t_c": [-6] * 72, "wind_ms": [wind] * 72,
                                         "precip_mm": [0] * 72}}}

    def test_mass_and_storage_balance(self):
        r = am.run_model(self.times, [self.asset("a"), self.asset("b")], "m", self.p, self.c)
        self.assertEqual(r["known_hours"], 72)
        v = r["checkpoints"]["72"]
        self.assertAlmostEqual(v["snow_deposited_kg"], v["snow_lost_kg"] + v["snow_retained_kg"], places=5)
        for h in r["hourly"]:
            w = h["water"]
            self.assertAlmostEqual(w["start_m3"] + w["inflow_m3"],
                                   w["end_m3"] + w["spill_m3"] + w["delivered_m3"])
            self.assertLessEqual(w["delivered_m3"], self.c["max_outflow_m3h"])

    def test_wind_stop_and_unknown(self):
        a = self.asset("a", wind=30)
        r = am.run_model(self.times, [a], "m", self.p, self.c)
        self.assertEqual(r["checkpoints"]["72"]["water_delivered_m3"], 0)
        a["meteo_by_model"]["m"]["precip_mm"][30] = None
        r = am.run_model(self.times, [a], "m", self.p, self.c)
        self.assertEqual(r["known_hours"], 30)
        self.assertIsNone(r["checkpoints"]["48"])

    def test_compaction_does_not_create_mass(self):
        swe, volume, loss = am.pack_step(100, .25, 0, (-8, -8, 0, 0, 0), 0, self.p)
        self.assertEqual(swe, 100)
        self.assertEqual(loss, 0)
        self.assertLess(volume, .25)

    def test_no_operational_result(self):
        d = {"kind": "SHADOW", "times": self.times, "assets": [self.asset("a")]}
        r = am.diagnose(d, am.DEMO)
        self.assertEqual(r["kind"], "HYPOTHETICAL_NETWORK")
        self.assertIsNone(r["actual_production_m3"])


if __name__ == "__main__":
    unittest.main()
