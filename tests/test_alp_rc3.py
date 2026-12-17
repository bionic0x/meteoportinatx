import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_operate import put,read,key
from alp_xema import normalize
from archive_store import LocalStore


class TestRc3(unittest.TestCase):
    def test_remote_readback(self):
        with tempfile.TemporaryDirectory() as d:
            store=LocalStore(d)
            h=put(store,b"test")
            self.assertEqual(read(store,h),b"test")
            self.assertEqual(put(store,b"test"),h)
            (Path(d)/key(h)).write_bytes(b"bad")
            with self.assertRaises(ValueError):
                read(store,h)

    def test_digest_path(self):
        with self.assertRaises(ValueError):
            key("../x")

    def test_qc(self):
        a={"codi_estacio":"DP","codi_variable":"32","data_lectura":"2026-12-17T09:00:00","valor_lectura":"-2.1","codi_estat":"T"}
        b={**a,"codi_estat":"V","data_lectura":"2026-12-17T09:30:00"}
        rows=normalize(json.dumps([a,b]).encode())
        self.assertFalse(rows[0]["validated"])
        self.assertTrue(rows[1]["validated"])
        self.assertEqual(rows[1]["value"],-2.1)
        with self.assertRaises(ValueError):
            normalize(json.dumps([a,a]).encode())
        missing={k:v for k,v in a.items() if k!="codi_estat"}
        r=normalize(json.dumps([missing]).encode())[0]
        self.assertIsNone(r["qc"])
        self.assertIsNone(r["value"])
        self.assertEqual(r["raw_numeric_value"],-2.1)
        self.assertFalse(r["validated"])
