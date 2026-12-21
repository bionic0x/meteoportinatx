import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_wfj_native_boundary_adaptation import boundary,digest,initial_memory,checked_checkpoint,seed_mesh


class NativeBoundaryTests(unittest.TestCase):
    def fixture(self):
        col=[{"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":e,"conductivity_w_m_k":.2}
             for e in (-105000.,-840000.)]
        columns=[copy.deepcopy(col),copy.deepcopy(col)]
        state={"schema":"wfj-h11-checkpoint/0.1","utc":"2017-03-30T12:00:00+00:00",
               "config":{"frozen":True},"columns":columns,"surface_pending_mm":[0.,0.],"soil_state":[0.,0.]}
        state["sha256_state"]=digest(state)
        result={"status":"COMPLETE","elapsed_seconds":1800.,"checkpoint":state,
                "last_columns":copy.deepcopy(columns),"remesh_events":[]}
        return result,[[(0,),(1,)] for _ in range(2)],[initial_memory(col) for _ in range(2)]

    def test_accepted_split_and_checkpoint(self):
        q,ids,mem=self.fixture();old=copy.deepcopy((q,ids,mem))
        state,lineages,memory,events=boundary(q,ids,mem,1800.,q["checkpoint"]["utc"],adaptive=True)
        self.assertEqual((q,ids,mem),old)
        self.assertEqual([len(x) for x in state["columns"]],[3,3])
        self.assertEqual([len(x) for x in memory],[3,3])
        self.assertEqual(lineages[0],[(0,0),(0,1),(1,)])
        self.assertEqual(state["surface_pending_mm"],q["checkpoint"]["surface_pending_mm"])
        self.assertTrue(all(x["event"]["kind"]=="SPLIT_GRADIENT_CELL" for x in events))
        self.assertEqual(checked_checkpoint(state)["columns"],state["columns"])

    def test_seeded_roots_and_conservation(self):
        q,_,_=self.fixture()
        native=q["last_columns"][0]*9
        layers,ids,report=seed_mesh(native,True)
        self.assertEqual(len(layers),51)
        self.assertEqual(ids,[[(i,) for i in range(51)]]*2)
        self.assertIsNot(ids[0],ids[1])
        self.assertLessEqual(max(abs(v) for v in report["closure"].values()),1e-7)
        x,ids,report=seed_mesh(native,False)
        self.assertEqual(x,native)
        self.assertIsNone(report)

    def test_control_and_rejected_interval(self):
        q,ids,mem=self.fixture()
        state,_,_,events=boundary(q,ids,mem,1800.,q["checkpoint"]["utc"],adaptive=False)
        self.assertEqual(state,q["checkpoint"]);self.assertEqual(events,[])
        for bad in (dict(q,status="THERMAL_REJECTED"),dict(q,remesh_events=[{"legacy":True}]),dict(q,elapsed_seconds=1799.)):
            with self.assertRaises(ValueError):
                boundary(bad,ids,mem,1800.,q["checkpoint"]["utc"],adaptive=True)
        with self.assertRaises(ValueError):
            boundary(q,ids,mem,1800.,"wrong",adaptive=True)


if __name__=="__main__":
    unittest.main()
