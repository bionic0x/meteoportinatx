from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_gfs025_native_surface as p
from archive_store import LocalStore

try:
    import eccodes as e
except ImportError:
    e=None


class NativeSurfaceTests(unittest.TestCase):
    def test_exact_bounded_requests(self):
        for lead in p.LEADS:
            u=urlsplit(p.request_url(lead))
            q=parse_qs(u.query,keep_blank_values=True)
            self.assertEqual(u.netloc,"nomads.ncep.noaa.gov")
            self.assertEqual(q["dir"],["/gfs.20261219/06/atmos"])
            self.assertEqual(q["file"],[f"gfs.t06z.pgrb2.0p25.f{lead:03}"])
            self.assertEqual(set(k for k in q if k.startswith("var_")),
                             {"var_TMP","var_RH","var_PRES","var_HGT","var_UGRD","var_VGRD"})
            self.assertNotIn("all_var",q)
            self.assertNotIn("all_lev",q)
        with self.assertRaises(ValueError):
            p.request_url(99)

    def test_stop_after_rate_limit_and_preserve_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            calls=[]
            def getter(url):
                calls.append(url)
                if len(calls)==2:
                    raise HTTPError(url,429,"limited",{},None)
                return b"fixture"
            with patch.object(p,"quota_gate"):
                result,h,path=p.capture(store,getter=getter,decoder=lambda raw,lead: {"fixture":lead},sleep=lambda _:None)
            self.assertEqual(len(calls),2)
            self.assertEqual(result["attempts"][0]["state"],"DECODED")
            self.assertEqual(result["attempts"][1]["http_status"],429)
            self.assertFalse(result["complete"])
            self.assertFalse(result["operational"])
            self.assertEqual(store.get("alp/objects/"+h[:2]+"/"+h),store.get(path))

    def test_decode_failure_preserves_received_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            def decoder(raw,lead):
                raise ValueError("fixture decode failure")
            with patch.object(p,"quota_gate"):
                result,_,_=p.capture(store,getter=lambda _:b"invalid",decoder=decoder,sleep=lambda _:None)
            a=result["attempts"][0]
            self.assertEqual(len(result["attempts"]),1)
            self.assertTrue(a["readback_verified"])
            self.assertEqual(store.get("alp/objects/"+a["raw_sha256"][:2]+"/"+a["raw_sha256"]),b"invalid")
            self.assertFalse(result["complete"])

    @unittest.skipUnless(e is not None,"ecCodes dedicated CI only")
    def test_synthetic_native_grib_and_rejections(self):
        vals={"temperature_k":270.,"relative_humidity_pct":70.,
              "surface_pressure_pa":80000.,"geopotential_height_gpm":1950.,
              "u10_ms":3.,"v10_ms":4.}
        messages=[]
        for key,(name,_) in p.FIELDS.items():
            gid=e.codes_grib_new_from_samples("regular_ll_sfc_grib2")
            try:
                for k,v in {"centre":7,"dataDate":20261219,"dataTime":600,
                            "Ni":7,"Nj":5,"latitudeOfFirstGridPointInDegrees":43.,
                            "longitudeOfFirstGridPointInDegrees":1.,
                            "latitudeOfLastGridPointInDegrees":42.,
                            "longitudeOfLastGridPointInDegrees":2.5,
                            "iDirectionIncrementInDegrees":.25,"jDirectionIncrementInDegrees":.25,
                            "jScansPositively":0,"iScansNegatively":0,
                            "typeOfLevel":key[3],"level":key[4],
                            "discipline":key[0],"parameterCategory":key[1],"parameterNumber":key[2],
                            "stepType":"instant","stepUnits":1,"forecastTime":12,
                            "uvRelativeToGrid":0}.items():
                    e.codes_set(gid,k,v)
                e.codes_set_values(gid,[vals[name]]*35)
                messages.append(e.codes_get_message(gid))
            finally:
                e.codes_release(gid)
        raw=b"".join(messages)
        result=p.decode(raw,12)
        self.assertEqual(len(result["required_fields"]),6)
        self.assertAlmostEqual(result["samples"]["DP"]["temperature_c"],-3.15,places=4)
        self.assertAlmostEqual(result["samples"]["DP"]["wind_speed_ms"],5.)
        for invalid,lead in ((raw,15),(raw+messages[0],12),(b"".join(messages[:-1]),12),(raw[:-1],12)):
            with self.assertRaises(ValueError):
                p.decode(invalid,lead)


if __name__=="__main__":
    unittest.main()
