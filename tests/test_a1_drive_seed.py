"""Synthetic transport guards, no OAuth or network."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_drive_seed as a  # noqa: E402


class Memory:
    def __init__(self):
        self.data={}
    def stat(self,key):
        return {"sha256":a.file_digest(self.data[key])} if key in self.data else None
    def put(self,key,value):
        self.data[key]=value
    def get(self,key):
        return self.data[key]
    def quota(self):
        return {"libre_bytes":2_000_000_000}


class Seed(unittest.TestCase):
    def test_exact_inventory(self):
        f={k:k.encode() for k in a.expected_paths()}
        idx=a.index_for(f)
        self.assertEqual(len(idx["files"]),10)
        self.assertFalse(idx["campaign_started"])
        f["unexpected"]=b"private"
        with self.assertRaises(ValueError):
            a.index_for(f)

    def test_dedup_readback_and_tamper(self):
        f={k:k.encode() for k in a.expected_paths()}
        store=Memory()
        with patch.object(a,"validate",return_value={"synthetic":1}):
            first=a.push(f,store)
            second=a.push(f,store)
            self.assertEqual(second["new_objects"],0)
            digest=first["manifest_sha256"]
            self.assertTrue(a.restore(digest,store)["remote_readback_verified"])
            key=a.object_path(a.file_digest(next(iter(f.values()))))
            store.data[key]=b"changed"
            with self.assertRaises(ValueError):
                a.restore(digest,store)

    def test_conflict(self):
        store=Memory();key=a.object_path(a.file_digest(b"abc"))
        store.data[key]=b"xyz"
        with self.assertRaises(ValueError):
            a.put_checked(store,key,b"abc")
