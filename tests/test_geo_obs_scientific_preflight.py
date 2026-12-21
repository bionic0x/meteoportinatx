import datetime as dt
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_scientific_preflight import canonical,sha,restore_status


class RestoreAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.t=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
        self.inv=[{"artifact_id":1,"run_id":2,"bytes":3,"sha256":"a"*64}]

    def row(self,t,prev=None,source="private_drive_archive",ok=True):
        status="PASS" if ok else "FAIL"
        row={"schema":"geo-obs-private-restore-drill/0.1","executed_utc":t.isoformat(),
             "source":source,"manifest_sha256":sha(canonical(self.inv)),"inventory":self.inv,
             "files":[{**self.inv[0],"status":status,"readback_verified":ok}],
             "status":status,"previous_receipt_sha256":prev,"read_only":True,
             "operational":False,"ledger_eligible":False}
        return row,sha(canonical(row))

    def test_exact_recurrence_and_failure(self):
        a=self.row(self.t)
        b=self.row(self.t+dt.timedelta(hours=24),a[1])
        now=self.t+dt.timedelta(hours=25)
        self.assertFalse(restore_status([a],self.inv,now)["recurring_restore_history_verified"])
        self.assertTrue(restore_status([a,b],self.inv,now)["recurring_restore_history_verified"])
        self.assertFalse(restore_status([a,b],self.inv,now)["actual_readback_verified_this_run"])
        fail=self.row(now,b[1],ok=False)
        self.assertFalse(restore_status([a,b,fail],self.inv,now)["recurring_restore_history_verified"])

    def test_timing_and_local_do_not_qualify(self):
        a=self.row(self.t)
        b=self.row(self.t+dt.timedelta(hours=23),a[1])
        now=self.t+dt.timedelta(days=1)
        self.assertFalse(restore_status([a,b],self.inv,now)["recurring_restore_history_verified"])
        a=self.row(self.t,source="local_archive")
        b=self.row(now,a[1],source="local_archive")
        self.assertFalse(restore_status([a,b],self.inv,now)["recurring_restore_history_verified"])

    def test_inconsistent_readback_and_chain_rejected(self):
        a=self.row(self.t)
        a[0]["files"][0]["bytes"]=4
        with self.assertRaises(ValueError):
            restore_status([a],self.inv,self.t)
        with self.assertRaises(ValueError):
            restore_status([(a[0],sha(canonical(a[0])))],self.inv,self.t)

    def test_future_and_stale(self):
        a=self.row(self.t)
        b=self.row(self.t+dt.timedelta(days=1),a[1])
        with self.assertRaises(ValueError):
            restore_status([a,b],self.inv,self.t)
        self.assertFalse(restore_status([a,b],self.inv,self.t+dt.timedelta(days=10))["recurring_restore_history_verified"])


if __name__=="__main__":
    unittest.main()
