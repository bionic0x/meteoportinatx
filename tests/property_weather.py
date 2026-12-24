"""Generative offline tests for UTC support, ensemble QC and physical bounds."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import weather_core as wc  # noqa: E402
from hypothesis import given, settings, strategies as st  # noqa: E402

DAY = "2026-12-20"
TIMES = [f"{DAY}T{hour:02d}:00" for hour in range(24)]
MODEL = "ecmwf_ifs025_ensemble"


class WeatherProperties(unittest.TestCase):
    @settings(max_examples=100, deadline=None, derandomize=True)
    @given(st.lists(st.integers(min_value=0, max_value=23), min_size=1, max_size=48))
    def test_complete_day_requires_exact_ordered_labels(self, hours):
        times = [TIMES[h] for h in hours]
        self.assertEqual(wc.complete_day(times, DAY, list(range(len(times)))),
                         hours == list(range(24)))

    @settings(max_examples=100, deadline=None, derandomize=True)
    @given(st.integers(min_value=0, max_value=23), st.integers(min_value=0, max_value=11),
           st.sampled_from([None, True, float("nan"), float("inf"), -0.1]))
    def test_invalid_member_never_votes(self, hour, member, bad):
        hourly = {"time": TIMES[:]}
        units = {}
        for j in range(12):
            key = f"snowfall_member{j:02d}_{MODEL}"
            hourly[key] = [0.0] * 24
            if j == member:
                hourly[key][hour] = bad
            units[key] = "cm"
        data = {"hourly": hourly, "hourly_units": units}
        result = wc.ensemble_daily(data)[DAY]
        row = result["metrics"]["snow_ge5"]["families"]["ecmwf"]
        self.assertEqual(row["members_valid"], 11)
        self.assertEqual(row["fraction"], 0)

    @settings(max_examples=150, deadline=None, derandomize=True)
    @given(st.floats(min_value=-35, max_value=35, allow_nan=False, allow_infinity=False),
           st.floats(min_value=0, max_value=35, allow_nan=False, allow_infinity=False),
           st.floats(min_value=550, max_value=1050, allow_nan=False, allow_infinity=False))
    def test_psychrometric_wet_bulb_bounded(self, temperature, depression, pressure):
        dew = temperature - depression
        wet = wc.wet_bulb_psychro(temperature, dew, pressure)
        self.assertLessEqual(dew, wet)
        self.assertLessEqual(wet, temperature)

    @settings(max_examples=100, deadline=None, derandomize=True)
    @given(st.floats(min_value=0, max_value=3500, allow_nan=False, allow_infinity=False),
           st.floats(min_value=0, max_value=1000, allow_nan=False, allow_infinity=False))
    def test_standard_pressure_nonincreasing(self, z, delta):
        self.assertGreater(wc.pressure_hpa_at(z + delta), 0)
        self.assertLessEqual(wc.pressure_hpa_at(z + delta), wc.pressure_hpa_at(z))


if __name__ == "__main__":
    unittest.main()
