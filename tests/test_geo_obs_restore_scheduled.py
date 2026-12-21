import datetime as dt
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_restore_scheduled import due,scheduled
from geo_obs_scientific_preflight import canonical,sha


class SchedulePolicyTests(unittest.TestCase):
    def setUp(self):
        self.t=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
        self.inv=[{"artifact_id":1,"run_id":2,"bytes":3,"sha256":"a"*64}]

    def row(self,t,prev=None,ok=True):
        status="PASS" if ok else "FAIL"
        row={"schema":"geo-obs-private-restore-drill/0.1","executed_utc":t.isoformat(),
             "source":"private_drive_archive","manifest_sha256":sha(canonical(self.inv)),
             "inventory":self.inv,"files":[{**self.inv[0],"status":status,"readback_verified":ok}],
             "status":status,"previous_receipt_sha256":prev,"read_only":True,
             "operational":False,"ledger_eligible":False}
        return row,sha(canonical(row))

    def test_bounds_and_failure(self):
        a=self.row(self.t);b=self.row(self.t+dt.timedelta(days=1),a[1])
        self.assertTrue(due([],self.inv,self.t)[0])
        self.assertFalse(due([a],self.inv,self.t+dt.timedelta(hours=23))[0])
        self.assertFalse(due([a,b],self.inv,self.t+dt.timedelta(days=7))[0])
        self.assertTrue(due([a,b],self.inv,self.t+dt.timedelta(days=8))[0])
        failed=self.row(self.t+dt.timedelta(days=2),b[1],ok=False)
        self.assertFalse(due([a,b,failed],self.inv,self.t+dt.timedelta(days=2,hours=1))[0])
        self.assertTrue(due([a,b,failed],self.inv,self.t+dt.timedelta(days=3))[0])

    def test_not_due_never_reads_provider(self):
        a=self.row(self.t);b=self.row(self.t+dt.timedelta(days=1),a[1])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"history"
            def blocked(*args):
                self.fail("provider called before due")
            out=scheduled(root,self.inv,lambda _: [a,b],blocked,self.t+dt.timedelta(days=2))
            self.assertEqual(out["status"],"SKIP_NOT_DUE")
            self.assertFalse(out["readback_attempted"])

    def test_invalid_history_fails_before_network(self):
        a=self.row(self.t);a[0]["files"][0]["bytes"]=4
        with tempfile.TemporaryDirectory() as d:
            def blocked(*args):
                self.fail("provider called on invalid history")
            with self.assertRaises(ValueError):
                scheduled(Path(d)/"history",self.inv,lambda _: [a],blocked,self.t+dt.timedelta(days=8))


if __name__=="__main__":
    unittest.main()
