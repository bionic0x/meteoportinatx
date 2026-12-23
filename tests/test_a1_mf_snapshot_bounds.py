import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_mf_matching as m

class SnapshotBounds(unittest.TestCase):
    def test_roundtrip_and_immutable(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);v={"rows":[{"T":"2.00","QT":"0"}]*5}
            m.dump_snapshot(root,"observations.json",v)
            path=root/"observations.json";raw=path.read_bytes()
            self.assertEqual(json.loads(raw),v)
            self.assertLess(len(raw),len(json.dumps(v,indent=2).encode()))
            m.check_snapshot(root,"observations.json",hashlib.sha256(raw).hexdigest())
            with self.assertRaises(FileExistsError):m.dump_snapshot(root,"observations.json",v)
            with self.assertRaisesRegex(ValueError,"digest"):
                m.check_snapshot(root,"observations.json","0"*64)

    def test_size_bound_not_relaxed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with patch.object(m.archive,"MAX_JSON",8):
                with self.assertRaisesRegex(ValueError,"matches.json: size"):
                    m.dump_snapshot(root,"matches.json",{"rows":[1,2,3]})
                self.assertFalse((root/"matches.json").exists())
                (root/"matches.json").write_bytes(b" "*9)
                with self.assertRaisesRegex(ValueError,"matches.json: size"):
                    m.check_snapshot(root,"matches.json","0"*64)

    def test_missing_original_is_distinct(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,"observations.json: missing"):
                m.check_snapshot(Path(td),"observations.json","0"*64)
