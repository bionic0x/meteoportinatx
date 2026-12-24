import json
import tempfile
import unittest
from scripts.archive_store import LocalStore
from scripts.sat_cycle import archive, hour, plan, should_sample


class Cycle(unittest.TestCase):
    def setUp(self):
        self.now = 1767225660
        self.li = dict(state="FRESH", through="2026-01-01T00:00:00Z", errors=0,
                       counts={k:{"30":{"250":0}} for k in ("pirineo","portinatx")})
        self.fci = dict(through=self.li["through"],
                        regions={k:dict(valid_fraction=1) for k in self.li["counts"]})
        self.state = {"last_fci":self.now-600,"minutes":30}

    def test_dispatch_cadence(self):
        self.assertFalse(should_sample(False, "workflow_dispatch", True))
        self.assertFalse(should_sample(False, "schedule", False))
        self.assertTrue(should_sample(False, "workflow_dispatch", False))
        self.assertTrue(should_sample(True, "workflow_dispatch", True))

    def test_calm(self):
        self.assertEqual(plan(self.li,self.state,self.now),(30,None,False))
        self.state["last_fci"] -= 1200
        self.assertTrue(plan(self.li,self.state,self.now)[2])

    def test_alert(self):
        self.li["counts"]["pirineo"]["30"]["250"]=1
        self.assertEqual(plan(self.li,self.state,self.now),(10,self.now,True))
        self.li["counts"]["pirineo"]["30"]["250"]=0
        self.state["activity"]=self.now-3500
        self.assertEqual(plan(self.li,self.state,self.now)[0],10)
        self.state["activity"]-=200
        self.assertEqual(plan(self.li,self.state,self.now)[0],30)
        self.assertEqual(plan(self.li,self.state,self.now,True)[0],10)

    def test_missing(self):
        self.assertEqual(plan({},self.state,self.now),(10,None,True))
        self.assertEqual(plan(self.li,self.state,self.now+600)[0],10)
        self.li["counts"]["portinatx"]["30"]=None
        self.assertEqual(plan(self.li,self.state,self.now)[0],10)

    def test_partial_then_valid(self):
        with tempfile.TemporaryDirectory() as root:
            store=LocalStore(root)
            for fci,status in [({},"verified"),({},"cached"),(self.fci,"verified"),(self.fci,"cached")]:
                data=json.dumps(hour.combine(self.li,fci,self.now)).encode()
                self.assertEqual(archive(store,data,self.state),status)
            self.assertEqual(archive(store,data,{}),"existing")
            altered=json.loads(data)
            altered["offset_seconds"]=6000
            store=LocalStore(root+"/corrupt")
            store.put("sat/hourly/2026/01/01/00.json",json.dumps(altered).encode())
            with self.assertRaises(ValueError):
                archive(store,data,{})

    def test_replay(self):
        from scripts.sat01_li import summarize
        t=self.now-60
        self.fci["through"]="2025-12-31T23:49:25Z"
        records={"MTI1":[[t-i*600-600,t-i*600,[]] for i in range(5)]}
        latest=summarize(records,self.now)
        out=hour.align(latest,self.fci,self.now,records,summarize)
        self.assertTrue(out["paired"])
        self.assertEqual(out["offset_seconds"],-35)
        self.assertEqual(out["latest_li"],latest)
