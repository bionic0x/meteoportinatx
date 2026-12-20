import sys
import unittest
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_ifs72_selective_mirror import PLAN, EXPECTED, prefix, request, StopAcquisition, verify_index

class SelectiveMirror(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(EXPECTED,21)
        self.assertNotIn(9,PLAN)
        self.assertNotIn(12,PLAN)
        self.assertIn("20261218060000-54h-oper-fc",prefix("aws",54))
    def test_retry_transport(self):
        calls=[]
        def fetch():
            calls.append(1)
            if len(calls)==1:
                raise TimeoutError()
            return b"ok"
        journal=[]
        self.assertEqual(request(fetch,(),journal,sleep=lambda _:None),b"ok")
        self.assertEqual(len(calls),2)
    def test_no_retry_rate_limit(self):
        journal=[]
        def fetch():
            raise HTTPError("https://example.invalid",429,"rate",{},None)
        with self.assertRaises(StopAcquisition):
            request(fetch,(),journal,sleep=lambda _:None)
        self.assertEqual(len(journal),1)
    def test_no_retry_corruption(self):
        journal=[]
        def fetch():
            raise ValueError("range mismatch")
        with self.assertRaises(ValueError):
            request(fetch,(),journal,sleep=lambda _:None)
        self.assertEqual(len(journal),1)
    def test_known_index_rejects_mismatch(self):
        with self.assertRaises(ValueError):
            verify_index(b"wrong",9)
