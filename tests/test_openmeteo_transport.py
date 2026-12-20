import io
from pathlib import Path
import sys
import unittest
from urllib.parse import parse_qs, urlsplit, urlencode
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"scripts")]
import pirineo_meta as pm  # noqa: E402
import nwp_capture as nwp  # noqa: E402
import openmeteo_transport as om  # noqa: E402


class OpenMeteoTransport(unittest.TestCase):
    def test_exact_urls_and_product_identity(self):
        points=[{"id":"p","lat":42.35,"lon":1.9,"elevation":1600}]
        for model,kind,builder,endpoint in (
            ("ncep_gfs_seamless","deterministic",pm.build_deterministic_url,om.FORECAST_URL),
            ("ncep_gefs_seamless","ensemble",pm.build_url,om.ENSEMBLE_URL)):
            expected=endpoint+"?"+urlencode({"latitude":"42.35","longitude":"1.9","elevation":"1600",
                "models":model,"hourly":",".join(pm.FIELDS),"forecast_days":15,"timezone":"UTC"})
            self.assertEqual(builder(model,points),expected)
            q=parse_qs(urlsplit(nwp.build_url(model,kind,points,10)).query)
            self.assertEqual(q["models"],[model])
            self.assertEqual(q["forecast_days"],["10"])
            self.assertEqual(q["hourly"],[",".join(nwp.VARIABLES)])
        with self.assertRaises(ValueError):
            pm.build_url("ncep_gfs_seamless",points)
        with self.assertRaises(ValueError):
            pm.build_deterministic_url("ncep_gefs_seamless",points)

    def test_profile_support_unchanged(self):
        points=[{"id":"p","lat":42.35,"lon":1.9,"elevation":1600}]
        q=parse_qs(urlsplit(nwp.build_url("ncep_gfs_seamless","perfil",points,3)).query)
        self.assertEqual(q["elevation"],["nan"])
        self.assertEqual(q["wind_speed_unit"],["ms"])
        self.assertEqual(q["hourly"],[",".join(nwp.PERFIL_VARS)])

    def test_bound_and_http_error_propagation(self):
        self.assertEqual(om.read_bounded("request",3,1,lambda *a,**k:io.BytesIO(b"abc"),"limit"),b"abc")
        with self.assertRaises(ValueError):
            om.read_bounded("request",3,1,lambda *a,**k:io.BytesIO(b"abcd"),"limit")
        def limited(*args,**kwargs):
            raise HTTPError("https://example.invalid",429,"limited",{},None)
        with self.assertRaises(HTTPError) as error:
            om.read_bounded("request",3,1,limited,"limit")
        self.assertEqual(error.exception.code,429)
