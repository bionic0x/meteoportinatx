import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_forcing import forcing, summarize, CELLS, BANDS, TIMES, RUNS  # noqa: E402


class ForcingTests(unittest.TestCase):
    def row(self):
        return {"latitude":42.56,"longitude":1.64,"elevation":1500,
                "utc_offset_seconds":0,"hourly":{"time":[TIMES[0].isoformat()],
                    "wind_speed_10m":[3],"wind_direction_10m":[270],"shortwave_radiation":[0]},
                "hourly_units":{"wind_speed_10m":"m/s","wind_direction_10m":"°","shortwave_radiation":"W/m²"}}

    def test_joint_coverage_fixed_denominator(self):
        with patch("geo05_grandvalira_forcing.sample_column",return_value=[1]), patch("geo05_grandvalira_forcing.interpolate",return_value={"tw_c":-4.}):
            s=summarize(self.row(),"icon_eu",42.56,1.64)
        self.assertEqual(s["known_tw_wind_shortwave_band_hours"],len(BANDS))
        self.assertEqual(s["expected_band_hours"],72*len(BANDS))
        self.assertEqual(s["field_known_hours"]["shortwave_radiation"],1)

    def test_missing_and_wrong_units(self):
        r=self.row()
        r["hourly_units"]["wind_speed_10m"]="km/h"
        self.assertIsNone(forcing(r,"icon_eu","wind_speed_10m",0))
        self.assertIsNone(forcing(r,"icon_eu","cloud_cover",0))
        self.assertEqual(forcing(r,"icon_eu","shortwave_radiation",0),0)

    def test_invalid_axis(self):
        r=self.row()
        r["hourly"]["time"]=["2026-12-18T17:00:00+01:00"]
        with self.assertRaises(ValueError):
            summarize(r,"icon_eu",42.56,1.64)

    def test_scope(self):
        self.assertEqual(len(CELLS),6)
        self.assertEqual(len(TIMES),72)
        self.assertEqual(RUNS["ncep_gfs025"],"2026-12-18T06:00")
