import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import a1_drive_recurrent as a  # noqa: E402


class Memory:
    def __init__(self):
        self.data={}
    def stat(self,key):
        return {"sha256":a.seed.file_digest(self.data[key])} if key in self.data else None
    def put(self,key,data):
        self.data[key]=data
    def get(self,key):
        return self.data[key]
    def list(self,key):
        return [k.rsplit("/",1)[1] for k in self.data if k.rsplit("/",1)[0]==key]
    def quota(self):
        return {"libre_bytes":2_000_000_000}


def assets(cid):
    return {s:{"name":f"captura-{cid}.{s}","digest":"sha256:"+a.seed.file_digest((cid+s).encode())}
            for s in ("manifest.json","tar.gz")}


def fetch(asset,token):
    return asset["name"].removeprefix("captura-").replace(".manifest.json","manifest.json").replace(".tar.gz","tar.gz").encode()


def descriptor(f,c,t,raw,tar):
    return {"family":f,"capture_id":c,"tag":t,"manifest_sha256":a.seed.file_digest(raw),
            "tar_sha256":a.seed.file_digest(tar),"files":3,"campaign_receipt":False}


class Recurrent(unittest.TestCase):
    def test_namespace(self):
        with self.assertRaises(ValueError):
            a.receipt_path("other","1-1")
    def test_incremental_backlog_restore_and_conflict(self):
        inv={("mf",cid):("archivo-a1-mf-2026-12",assets(cid)) for cid in ("1-1","2-1")}
        store=Memory()
        with patch.object(a,"inventory",return_value=(inv,[])),patch.object(a,"fetch",side_effect=fetch),patch.object(a,"descriptor",side_effect=descriptor):
            first=a.copy(store,None,1)
            self.assertEqual(first["pending"],1)
            self.assertEqual(a.restore(store,first["manifest_sha256"])["restored_packages"],1)
            second=a.copy(store,None,1)
            self.assertEqual(second["pending"],0)
            self.assertEqual(second["already_known"],1)
            self.assertEqual(a.restore(store,second["manifest_sha256"])["restored_packages"],2)
            third=a.copy(store,None,1)
            self.assertEqual(third["copied"],0)
            inv[("mf","1-1")][1]["tar.gz"]["digest"]="sha256:"+"0"*64
            with self.assertRaises(ValueError):
                a.copy(store,None,1)
