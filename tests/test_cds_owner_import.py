"""Synthetic reconciliation contract; no real original or credentials."""
import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import cds_owner_import as m
import cds_owner_handoff as handoff
import copernicus_native as cds


class Store:
    def __init__(self):
        self.data = {}
    def stat(self, path):
        if path not in self.data:
            return None
        raw = self.data[path]
        return {"sha256":cds.digest(raw),"size":len(raw)}
    def get(self,path):
        return self.data[path]
    def put(self,path,raw):
        if path in self.data and self.data[path] != raw:
            raise ValueError("conflict")
        self.data[path] = raw
    def quota(self):
        return {"libre_bytes":4_000_000_000}


def bundle(stems, corrupt=False):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for stem in stems:
            q=m.expected()[stem]
            raw=(b"GRIB"+bytes([0,0,12,1])+b"7777")*cds.count(q)
            sha=cds.digest(raw)
            rec={"dataset":cds.DATASET,"request":q,"status":m.SOURCE_STATUS,
                 "bytes":len(raw),"sha256":sha,"grib_messages":cds.count(q)}
            z.writestr(stem+".grib.bin",raw)
            z.writestr(stem+".receipt.json",cds.encode(rec))
            z.writestr(stem+".grib.sha256.bin",("0"*64 if corrupt else sha)+"  "+stem+".grib\n")
    return buf.getvalue()


class Tests(unittest.TestCase):
    def test_handoff_idempotent(self):
        raw=bundle(m.expected())
        store=Store()
        first=handoff.publish(store,raw)
        self.assertEqual(first["state"],"HANDOFF_CREATED_READBACK_VERIFIED")
        self.assertEqual(set(store.data),{m.HANDOFF})
        self.assertEqual(m.locate_bundle(store)[0],m.HANDOFF)
        self.assertEqual(handoff.publish(store,raw)["state"],"EXISTING_VISIBLE_VERIFIED")

    def test_handoff_prefer_original_and_reject_conflicts(self):
        raw=bundle(m.expected())
        store=Store()
        store.data[m.COMPLETE]=b"other"
        store.data[m.HANDOFF]=raw
        with self.assertRaises(ValueError):
            handoff.publish(store,raw)
        self.assertEqual(m.locate_bundle(store)[0],m.COMPLETE)
        self.assertEqual(store.data[m.COMPLETE],b"other")

    def test_handoff_no_partial(self):
        store=Store()
        with self.assertRaises(ValueError):
            handoff.publish(store,bundle(list(m.expected())[:1]))
        self.assertEqual(store.data,{})

    def test_exact_plan(self):
        self.assertEqual(len(m.expected()),9)
        self.assertEqual(sum(cds.count(q) for q in m.expected().values()),71760)
    def test_partial(self):
        records=m.inspect_bundle(bundle(list(m.expected())[:1]))
        self.assertEqual(m.summary(records)["state"],"PARTIAL_INVENTORY_VERIFIED")
        store=Store()
        with self.assertRaises(ValueError):
            m.reconcile(store,records)
        self.assertEqual(store.data,{})
    def test_bad_sidecar(self):
        with self.assertRaises(ValueError):
            m.inspect_bundle(bundle(list(m.expected())[:1],True))
    def test_complete_reconcile(self):
        records=m.inspect_bundle(bundle(m.expected()))
        store=Store()
        with patch.object(cds,"select_remote",side_effect=AssertionError("CDS forbidden")):
            first=m.reconcile(store,records)
            self.assertEqual(first["newly_imported"],9)
            self.assertEqual(first["fields"],71760)
            self.assertFalse(first["operational"])
            self.assertTrue(all(cds.restore(store,q)["remote_job_id"] is None for q in m.expected().values()))
            second=m.reconcile(store,records)
            self.assertEqual(second["already_present"],9)
            self.assertEqual(second["newly_imported"],0)
    def test_conflict_no_write(self):
        records=m.inspect_bundle(bundle(m.expected()))
        store=Store()
        _,req,raw,_,_=records[-1]
        different=b"GRIB"+bytes([0,0,16,1])+b"ABCD7777"+raw[12:]
        cds.preserve(store,req,different,"existing")
        previous=store.data.copy()
        with self.assertRaises(ValueError):
            m.reconcile(store,records)
        self.assertEqual(previous,store.data)


if __name__=="__main__":
    unittest.main()
