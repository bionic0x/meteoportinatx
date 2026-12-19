import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import alp_rc4_multiscale_shadow as s


def fixture():
    station = s.rc.STATIONS["DP"]
    h = {"time": ["2026-12-20T01:00","2026-12-20T02:00"],
         "temperature_2m": [-2,-2], "dew_point_2m": [-4,-4],
         "surface_pressure": [950,950], "temperature_850hPa": [-6,-6],
         "relative_humidity_850hPa": [80,80], "geopotential_height_850hPa": [1800,1800],
         "wind_speed_10m": [1.,1.], "wind_direction_10m": [0.,0.]}
    units = {"temperature_2m":"°C","dew_point_2m":"°C","surface_pressure":"hPa",
             "temperature_850hPa":"°C","relative_humidity_850hPa":"%",
             "geopotential_height_850hPa":"m","wind_speed_10m":"m/s","wind_direction_10m":"°"}
    row = {"latitude":station["lat"],"longitude":station["lon"],"elevation":800,
           "utc_offset_seconds":0,"hourly":h,"hourly_units":units}
    terrain = {"schema":"alp-rc4-exact-station-grid/1","source_sha256":s.EXPECTED_SHA256,
               "crs":"EPSG:32631","pixel_m":30,"operational":False,
               "stations":{"DP":{"station":station,"dem_z_m":1096.,
                   "nested_window_check":{"state":"PASS","n":4489,"max_cell_difference_m":0.},
                   "tpi_m":{"1000":7.,"5000":-135.},"sx_deg":{"N":0.}}}}
    review = {"schema":"alp-rc4-sx-station-review/1","station_id":"DP","station":station,
              "review_state":"APPROVED_FOR_EXPERIMENT","reviewer":"synthetic fixture only",
              "reviewed_utc":"2026-12-19T10:00Z","tpi_1000m_m":7.,"tpi_5000m_m":-135.,
              "sx_method":"geo05_relieve.sx:300m:30m:7rays:15deg","sx_deg":{"N":0.}}
    return row,terrain,review


def assemble(row,terrain,review):
    a,b = s.rc.canonical(row),s.rc.canonical(terrain)
    q = s.rc.canonical({**review,"report_sha256":s.digest(b)})
    return s.assemble(a,"DP","icon_eu","2026-12-19T18:00Z","2026-12-19T21:00Z",
                      s.digest(a),b,s.digest(b),q,s.digest(q))


class MultiscaleShadowTests(unittest.TestCase):
    def test_primary_alternatives_common_support(self):
        r = assemble(*fixture())
        self.assertEqual(r["n_common_temperature"],1)
        self.assertEqual(r["n_common_model_tw"],1)
        v = r["periods"][0]["common_temperature"]
        self.assertEqual(v["M2"],v["vertical"])
        self.assertAlmostEqual(v["M3"],v["vertical"]-1.35)
        self.assertEqual(r["periods"][0]["M2"]["config_sha256"],s.cold.sha(s.cold.COEFFICIENTS))
        self.assertFalse(r["publication_attested"])
        self.assertFalse(r["operational"])

    def test_unknown_wind_excludes_both_not_neutral(self):
        row,t,q=fixture()
        row["hourly"]["wind_speed_10m"][1]=None
        r=assemble(row,t,q)
        self.assertEqual(r["n_periods"],1)
        self.assertEqual(r["n_common_temperature"],0)
        self.assertIsNone(r["periods"][0]["common_model_tw"])

    def test_no_late_or_inconsistent_review(self):
        for change in ({"review_state":"PENDING"},{"tpi_5000m_m":-999.},
                       {"reviewed_utc":"2026-12-20T02:00Z"},{"sx_deg":{"N":20.}}):
            row,t,q=fixture()
            with self.assertRaises(ValueError):
                assemble(row,t,{**q,**change})

    def test_bad_geometry_and_hash_rejected(self):
        row,t,q=fixture()
        t["stations"]["DP"]["nested_window_check"]["n"]=1
        with self.assertRaises(ValueError):
            assemble(row,t,q)
        row,t,q=fixture()
        a,b=s.rc.canonical(row),s.rc.canonical(t)
        r=s.rc.canonical({**q,"report_sha256":s.digest(b)})
        with self.assertRaises(ValueError):
            s.assemble(a,"DP","icon_eu","2026-12-19T18:00Z","2026-12-19T21:00Z",
                       s.digest(a),b,"0"*64,r,s.digest(r))
