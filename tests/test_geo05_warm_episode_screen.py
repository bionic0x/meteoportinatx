import json
import sys
import unittest
from datetime import datetime,timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_warm_episode_screen import qc, screen, metadata, VARIABLES, records


class WarmScreenTests(unittest.TestCase):
    def setUp(self):
        self.start=datetime(2026,12,15)
        self.end=self.start+timedelta(hours=12,minutes=30)
        self.rows=[]
        for i in range(25):
            t=self.start+timedelta(minutes=30*i)
            for k,v in (("32",3),("33",95),("35",.1),("38",10-i/10),("36",0)):
                self.rows.append({"codi_estacio":"Z3","codi_variable":k,"codi_base":"SH",
                    "data_lectura":t.isoformat(),"codi_estat":"V","valor_lectura":str(v)})

    def test_candidate_not_melt(self):
        d,c=qc(self.rows,"Z3",self.start,self.end)
        r=screen(d,self.start,self.end)
        self.assertEqual(r["counts"]["windows_complete"],1)
        s=r["nonoverlapping_candidates"][0]
        self.assertEqual(s["classification"],"WARM_WET_DEPTH_DECLINE")
        self.assertEqual(s["depth_decline_mm"],24)
        self.assertAlmostEqual(s["interior_precip_mm"],2.3)
        self.assertEqual(c["valid_38"],25)

    def test_duplicate_or_invalid_blocks_window(self):
        d,c=qc(self.rows+[self.rows[0]],"Z3",self.start,self.end)
        self.assertEqual(c["duplicate_keys"],1)
        self.assertEqual(screen(d,self.start,self.end)["counts"]["windows_missing_core"],1)
        self.rows[0]["codi_estat"]="N"
        d,c=qc(self.rows,"Z3",self.start,self.end)
        self.assertEqual(c["invalid_status"],1)
        self.assertFalse(screen(d,self.start,self.end)["nonoverlapping_candidates"])

    def test_metadata_units(self):
        rows=[{"codi_variable":k,"nom_variable":v[0],"unitat":v[1]} for k,v in VARIABLES.items()]
        self.assertEqual(len(metadata(json.dumps(rows).encode())),5)
        rows[-1]["unitat"]="mm"
        with self.assertRaises(ValueError):
            metadata(json.dumps(rows).encode())

    def test_truncation_and_wrong_station(self):
        with self.assertRaises(ValueError):
            records(json.dumps([{}]*5000).encode())
        with self.assertRaises(ValueError):
            qc(self.rows,"Z9",self.start,self.end)
