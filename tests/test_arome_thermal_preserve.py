import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_thermal_preserve as a


class ThermalArchive(unittest.TestCase):
    def fixture(self):
        field=b"fixture"
        sha=hashlib.sha256(field).hexdigest()
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("IP1.grib2",field)
            z.writestr("receipt.json",json.dumps({"cycle":"2026-12-20T06:00:00Z","packages":{
                "IP1":{"state":"VERIFIED","bytes":len(field),"sha256":sha}}}))
        raw=b.getvalue()
        return raw,{"run":1,"size":len(raw),"sha":hashlib.sha256(raw).hexdigest(),
                    "fields":{"IP1.grib2":(len(field),sha)}}

    def test_exact_member_and_no_overwrite(self):
        raw,p=self.fixture()
        self.assertIn("IP1.grib2",a.verify(raw,p))
        with self.assertRaises(ValueError):
            a.verify(raw+b"x",p)
        store=Mock()
        store.name="fixture"
        store.stat.return_value={"size":p["size"],"sha256":p["sha"]}
        store.get.return_value=raw
        downloader=Mock()
        self.assertEqual(a.preserve(store,downloader,{1:p})["original_fields_verified"],1)
        downloader.assert_not_called()
        store.put.assert_not_called()

    def test_conflict_stops(self):
        raw,p=self.fixture()
        store=Mock()
        store.stat.return_value={"size":0,"sha256":"wrong"}
        downloader=Mock()
        with self.assertRaises(ValueError):
            a.preserve(store,downloader,{1:p})
        downloader.assert_not_called()
