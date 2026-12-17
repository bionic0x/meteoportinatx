import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo05_ax_validacion as av


class AxValidation(unittest.TestCase):
    def test_metrics_and_degenerate_class(self):
        r = av.metrics([(True,True),(True,False),(False,True),(False,False)])
        self.assertEqual(r["balanced_accuracy"], .5)
        self.assertEqual(r["frequency_bias"], 1)
        self.assertIsNone(av.metrics([(False,False)])["balanced_accuracy"])
        self.assertIsNone(av.metrics([])["accuracy"])

    def test_shared_support(self):
        times = av.af.times_axis("2026-11-23", "2026-11-25")
        obs = {str(th): av.ax.night_windows(times, [-8]*len(times), th) for th in av.ax.THRESHOLDS}
        station = {"point":{"elevation":1781}, "policies":{"validated_only":{"nights":obs}}}
        h = {"time":times, "temperature_2m_previous_day1":[-8]*len(times),
             "dew_point_2m_previous_day1":[-9]*len(times)}
        h2 = dict(h)
        h2["temperature_2m_previous_day1"] = [None]*24 + [-8]*(len(times)-24)
        r = av.verification({"s":station}, {"a":{"s":{"hourly":h}}, "b":{"s":{"hourly":h2}}}, times)
        row = r["s"]["archived_D1"]["-2"]
        self.assertEqual(row["models"]["a"]["n"],2)
        self.assertEqual(row["models"]["b"]["n"],2)
        self.assertEqual(row["persistence"]["n"],1)
        self.assertIsNone(row["validated_skill"])

    def test_spatial_contrast(self):
        def station(z,t):
            return {"point":{"elevation":z}, "policies":{"validated_only":{"temperature_c":t}}}
        o={"09023002":station(1090,[0,None]),"09024004":station(1781,[2,3])}
        r=av.thermal_contrast(o,["a","b"])
        self.assertEqual(r["paired_hours"],1)
        self.assertEqual(r["high_warmer_hours"],1)


if __name__ == "__main__":
    unittest.main()
