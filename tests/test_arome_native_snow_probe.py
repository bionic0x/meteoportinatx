import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_native_snow_probe as p  # noqa: E402


class NativeSnow(unittest.TestCase):
    def test_exact_metadata(self):
        meta={"centre":"lfpw","dataDate":20261220,"dataTime":600,"validityDate":20261220,
              "validityTime":700,"stepType":"accum","stepUnits":1,"startStep":0,"endStep":1,
              "shortName":"tsnowp","typeOfLevel":"surface","level":0,"units":"kg m**-2",
              "gridType":"regular_ll","iDirectionIncrementInDegrees":.01,"jDirectionIncrementInDegrees":.01}
        p.validate(meta)
        for key,value in (("centre","kwbc"),("dataTime",900),("endStep",2),("startStep",1),
                          ("shortName","sd"),("units","cm"),("iDirectionIncrementInDegrees",.025)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                p.validate(meta|{key:value})

    def test_unknown_preserves_received_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            raw=b"GRIB-invalid-fixture-7777"
            def reject(path):
                raise ValueError("synthetic decoder rejection")
            out=Path(d)/"out"
            result=p.run(out,getter=lambda _:raw,decoder=reject)
            self.assertEqual(result["state"],"UNKNOWN")
            self.assertIsNone(result["snow_depth_cm"])
            self.assertEqual((out/"SP2.grib2").read_bytes(),raw)
            self.assertEqual(len(result["attempts"]),2)

    def test_rate_limit_stops(self):
        with tempfile.TemporaryDirectory() as d:
            def limited(url):
                raise HTTPError(url,429,"limited",{},None)
            result=p.run(Path(d)/"out",getter=limited)
            self.assertEqual(len(result["attempts"]),1)
            self.assertEqual(result["attempts"][0]["http_status"],429)
