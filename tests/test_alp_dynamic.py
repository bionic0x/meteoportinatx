import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_dynamic import align


class TestDynamic(unittest.TestCase):
    def fixture(self):
        def enc(v):
            return json.dumps(v).encode()
        def h(v):
            return hashlib.sha256(v).hexdigest()
        topo=enc({"schema":"alp-topology-candidates/1","ways":[{"osm_id":"way/1","domains":["masella"]}]})
        mesh=enc({"schema":"alp-mesh/1","source_sha256":{"terrain":"a"},"paths":[{"kind":"piste","id":"way/1"}]})
        m={"model":"gfs","cycle":"2026-12-17T00:00:00+00:00","captured_at":"2026-12-17T08:00:00+00:00",
           "record_sha256":"b","stations":{"masella":{"model_surface_m":1500,
           "times_utc":["2026-12-17T10:00:00+00:00"],"bands":{"1600":[{"t_c":-2,"tw_c":-3}]}}}}
        micro=enc({"schema":"alp-microclimate/1","source_sha256":{"terrain":"a","topology":h(topo)},"models":[m]})
        f=enc({"schema":"alp-forecast/1","source_sha256":{"microclimate":h(micro)},"calibrated":False,"hours":240,
               "first_hour_utc":"2026-12-17T10:00:00+00:00","last_hour_utc":"2026-12-27T09:00:00+00:00","profiles":[m]})
        return {"mesh":mesh,"micro":micro,"forecast":f,"topology":topo}

    def test_alignment(self):
        r=align(self.fixture())
        b=r["models"][0]["stations"]["masella"]["bands"]["1600"]
        self.assertEqual(len(b),240)
        self.assertEqual(b[0],[-2,-3])
        self.assertTrue(all(v is None for v in b[1:]))
        self.assertIsNone(r["opening_probability"])

    def test_hash(self):
        r=self.fixture()
        r["micro"]+=b" "
        with self.assertRaises(ValueError):
            align(r)
