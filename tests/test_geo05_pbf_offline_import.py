import hashlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import geo05_pbf_offline_import as m

RING=[(1.62,42.53),(1.72,42.53),(1.72,42.57),(1.62,42.57),(1.62,42.53)]
A=(1.65,42.55)
B=(1.66,42.56)
C=(1.67,42.56)
WAYS=[{"id":1,"tags":{"aerialway":"chair_lift"},"nodes":[10,11],"coords":[A,B]},
      {"id":2,"tags":{"piste:type":"downhill"},"nodes":[11,12],"coords":[B,C]}]


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.raw=b"synthetic fixture; not a provider PBF"
        self.pbf=self.root/m.NAME
        self.pbf.write_bytes(self.raw)
        self.side=self.root/(m.NAME+".md5")
        self.side.write_text(hashlib.md5(self.raw,usedforsecurity=False).hexdigest()+"  "+m.NAME+"\n")
        self.sha=hashlib.sha256(self.raw).hexdigest()
        self.geo=self.root/"boundary.geojson"
        self.out=self.root/"result"

    def run_import(self,sha=None):
        with patch.object(m,"boundary",return_value=RING), patch.object(m,"read_pbf",return_value=(WAYS,{"generator":"synthetic"})) as parser, patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            d=m.import_extract(self.pbf,self.side,self.geo,sha or self.sha,self.out)
        return d,parser

    def test_verified_copy_and_exact_endpoint(self):
        d,parser=self.run_import()
        self.assertEqual(d["status"],"CAPTURED_CANDIDATES")
        self.assertTrue(d["byte_integrity_verified"])
        self.assertFalse(d["provider_authenticity_verified"])
        self.assertFalse(d["operational"])
        self.assertEqual(d["summary"]["shared_endpoint_records"],1)
        parser.assert_called_once_with(self.out/m.NAME)
        self.assertEqual((self.out/m.NAME).read_bytes(),self.raw)

    def test_bad_sha_blocks_parser(self):
        d,parser=self.run_import("0"*64)
        self.assertEqual(d["status"],"UNKNOWN")
        self.assertIsNone(d["source_sha256"])
        parser.assert_not_called()
        self.assertFalse((self.out/"topology.json").exists())

    def test_bad_sidecar_blocks_parser(self):
        self.side.write_text("0"*32+"  "+m.NAME+"\n")
        d,parser=self.run_import()
        self.assertEqual(d["status"],"UNKNOWN")
        parser.assert_not_called()

    def test_existing_destination_rejected(self):
        self.out.mkdir()
        (self.out/"topology.json").write_text("old")
        with self.assertRaises(FileExistsError):
            self.run_import()
        self.assertEqual((self.out/"topology.json").read_text(),"old")

    def test_boundary_failure_blocks_parser(self):
        with patch.object(m,"read_pbf") as parser:
            d=m.import_extract(self.pbf,self.side,self.geo,self.sha,self.out)
        self.assertEqual(d["status"],"UNKNOWN")
        parser.assert_not_called()
        self.assertTrue((self.out/"receipt.json").exists())

    @unittest.skipUnless(importlib.util.find_spec("osmium") is not None, "Real synthetic PBF exercised in dedicated workflow")
    def test_real_synthetic_pbf(self):
        import osmium
        self.pbf.unlink()
        writer=osmium.SimpleWriter(str(self.pbf))
        try:
            for n,p in ((10,A),(11,B),(12,C)):
                writer.add_node(osmium.osm.mutable.Node(id=n,location=p))
            writer.add_way(osmium.osm.mutable.Way(id=1,nodes=[10,11],tags={"aerialway":"chair_lift"}))
            writer.add_way(osmium.osm.mutable.Way(id=2,nodes=[11,12],tags={"piste:type":"downhill"}))
        finally:
            writer.close()
        raw=self.pbf.read_bytes()
        self.side.write_text(hashlib.md5(raw,usedforsecurity=False).hexdigest()+"  "+m.NAME+"\n")
        with patch.object(m,"boundary",return_value=RING), patch("urllib.request.urlopen",side_effect=AssertionError("network forbidden")):
            d=m.import_extract(self.pbf,self.side,self.geo,hashlib.sha256(raw).hexdigest(),self.out)
        self.assertEqual(d["status"],"CAPTURED_CANDIDATES",d)
        self.assertEqual(d["summary"]["lift_ways"],1)
        self.assertEqual(d["summary"]["piste_ways"],1)
        self.assertEqual(d["summary"]["shared_endpoint_records"],1)
        self.assertFalse(d["operational"])
