import hashlib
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

    def test_viirs_name(self):
        self.assertEqual(p.approved_link("viirs_snow",
            "https://data.nsidc.earthdatacloud.nasa.gov/protected/VNP10A1.A2025060.h18v04.002.nc"),
            "VNP10A1.A2025060.h18v04.002.nc")


if __name__ == "__main__":
    unittest.main()
