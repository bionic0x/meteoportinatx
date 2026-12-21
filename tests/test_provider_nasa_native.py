import hashlib
import tempfile
from urllib.error import HTTPError
from email.message import Message
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_nasa_native as p

URL = "https://gpm1.gesdisc.eosdis.nasa.gov/data/3B-HHR-L.MS.MRG.3IMERG.20251012-S000000-E002959.0000.V07B.HDF5"
RAW = b"\x89HDF\r\n\x1a\nfixture"


class Store:
    def __init__(self):
        self.data = {}

    def quota(self):
        return {"libre_bytes": 4_000_000_000}

    def stat(self, path):
        if path not in self.data:
            return None
        raw = self.data[path]
        return {"size": len(raw), "sha256": p.public.sha(raw)}

    def get(self, path):
        return self.data[path]

    def put(self, path, raw):
        if path in self.data and self.data[path] != raw:
            raise ValueError("conflict")
        self.data[path] = raw


def metadata(url):
    gid, cid, day = p.TARGETS["imerg_late"]
    return p.public.encode({"hits": 1, "items": [{"meta": {"concept-id": gid,
        "collection-concept-id": cid, "revision-id": 1}, "umm": {
        "TemporalExtent": {"RangeDateTime": {"BeginningDateTime": day + "T00:00:00Z",
                                            "EndingDateTime": day + "T00:29:59Z"}},
        "RelatedUrls": [{"Type": "GET DATA", "URL": URL}],
        "DataGranule": {"ArchiveAndDistributionInformation": [
            {"Name": URL.rsplit("/", 1)[-1], "Checksum": {
                "Algorithm": "SHA-256", "Value": hashlib.sha256(RAW).hexdigest()}}]}}}]})


def transfer(product, url, token, target):
    target.write_bytes(RAW)


class NativeTests(unittest.TestCase):
    def test_safe_signed_redirect_without_bearer(self):
        signed="https://s3.us-west-2.amazonaws.com/bucket/file?X-Amz-Signature=a&X-Amz-Credential=b&X-Amz-Expires=60&X-Amz-Date=c"
        class Response(io.BytesIO):
            status=200
            headers={"Content-Length":str(len(RAW))}
        class Opener:
            def __init__(self):
                self.calls=[]
            def open(self,req,timeout):
                self.calls.append(req)
                if len(self.calls)==1:
                    headers=Message()
                    headers["Location"]=signed
                    raise HTTPError(URL,302,"redirect",headers,io.BytesIO(b""))
                return Response(RAW)
        op=Opener()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"original.h5"
            p.download("imerg_late",URL,"test-token",out,opener=op)
            self.assertEqual(out.read_bytes(),RAW)
        self.assertEqual(op.calls[0].get_header("Authorization"),"Bearer test-token")
        self.assertIsNone(op.calls[1].get_header("Authorization"))

    def test_redirect_rejects_login_unsigned_and_foreign(self):
        host="gpm1.gesdisc.eosdis.nasa.gov"
        for dest in ("https://urs.earthdata.nasa.gov/login",
                     "https://s3.us-west-2.amazonaws.com/bucket/file",
                     "https://evil.example/file?X-Amz-Signature=x",
                     "http://s3.us-west-2.amazonaws.com/file"):
            with self.assertRaises(p.TransportFailure):
                p.redirect_destination("imerg_late",host,URL,dest,URL.rsplit("/",1)[-1])

    def test_pinned_identity(self):
        _, item, url = p.discover("imerg_late", metadata)
        self.assertEqual(item["granule_id"], p.TARGETS["imerg_late"][0])
        self.assertEqual(url, URL)
        self.assertTrue(p.verify(RAW, item)["provider_checksum_verified"])

    def test_allowlist(self):
        for url in (URL.replace("https:", "http:"),
                    URL.replace("gpm1.gesdisc.eosdis.nasa.gov", "evil.example"),
                    URL + "?token=abc", URL.replace("20251012", "20251013")):
            with self.assertRaises(ValueError):
                p.approved_link("imerg_late", url)

    def test_checksum(self):
        _, item, _ = p.discover("imerg_late", metadata)
        with self.assertRaises(ValueError):
            p.verify(RAW + b"x", item)
        with self.assertRaises(ValueError):
            p.verify(b"<html>auth</html>", item)

    def test_preserve_and_restore(self):
        store = Store()
        a = p.acquire("imerg_late", store, "test", metadata, transfer)
        self.assertEqual(a["state"], "NATIVE_BYTES_READBACK_VERIFIED")
        self.assertFalse(a["receipt"]["operational"])
        def fail(*args):
            self.fail("duplicate download")
        b = p.acquire("imerg_late", store, "test", metadata, fail)
        self.assertEqual(b["state"], "EXISTING_VERIFIED")
        self.assertEqual(a["receipt"], b["receipt"])
        del store.data[next(x for x in store.data if x.endswith("receipt.json"))]
        with self.assertRaises(ValueError):
            p.acquire("imerg_late", store, "test", metadata, fail)

    def test_extended_formats(self):
        modis = "https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/MCD43A3.061/MCD43A3.A2025060.h18v04.061.2025068123456.hdf"
        smap = "https://data.nsidc.earthdatacloud.nasa.gov/protected/SMAP_L4_SM_gph_20251012T013000_Vv8010_001.h5"
        name = p.approved_link("modis_albedo", modis)
        raw = b"\x0e\x03\x13\x01fixture"
        self.assertEqual(p.verify(raw,{"name":name,"provider_checksums":[]})["format"],"HDF4_SIGNATURE_ONLY")
        self.assertTrue(p.approved_link("smap_l4", smap).endswith(".h5"))
        for product,url in (("modis_albedo",modis.replace("h18v04","h19v04")),
                            ("smap_l4",smap.replace("013000","043000"))):
            with self.assertRaises(ValueError):
                p.approved_link(product,url)

    def test_changed_inventory_fails(self):
        with self.assertRaises(ValueError):
            p.select_extended("modis_albedo",[],p.TARGETS["modis_albedo"][1],"2025-03-01")

    def test_viirs_name(self):
        self.assertEqual(p.approved_link("viirs_snow",
            "https://data.nsidc.earthdatacloud.nasa.gov/protected/VNP10A1.A2025060.h18v04.002.nc"),
            "VNP10A1.A2025060.h18v04.002.nc")


if __name__ == "__main__":
    unittest.main()
