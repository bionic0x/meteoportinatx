import json
import sys
import unittest
from datetime import timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_november_warm_screen import windows,combine,START,END


class NovemberTests(unittest.TestCase):
    def test_partition(self):
        w=windows()
        self.assertEqual(w[0][0],START)
        self.assertEqual(w[-1][1],END)
        self.assertEqual(w[0][1],w[1][0])
        self.assertEqual(w[1][1],w[2][0])

    def test_cross_boundary_and_censoring(self):
        a,b=windows()[:2]
        t0=a[1]-timedelta(hours=6)
        rows=[[],[]]
        for i in range(25):
            t=t0+timedelta(minutes=30*i)
            for k,v in (("32",3),("33",95),("35",.1),("38",10-i/10)):
                rows[int(t>=a[1])].append({"codi_estacio":"Z3","codi_variable":k,"codi_base":"SH",
                    "data_lectura":t.isoformat(),"codi_estat":"V","valor_lectura":str(v)})
        chunks=[(*a,json.dumps(rows[0]).encode()),(*b,json.dumps(rows[1]).encode())]
        _,s=combine(chunks,"Z3")
        self.assertEqual(s["counts"]["windows_expected"],708)
        self.assertEqual(s["counts"]["windows_complete"],1)
        self.assertEqual(s["nonoverlapping_candidates"][0]["classification"],"WARM_WET_DEPTH_DECLINE")
        _,s=combine(chunks[:1],"Z3")
        self.assertEqual(s["counts"]["windows_missing_core"],708)
        self.assertFalse(s["nonoverlapping_candidates"])

    def test_no_rows_is_unknown_support(self):
        _,s=combine([],"Z9")
        self.assertEqual(s["counts"]["windows_missing_core"],708)
        self.assertFalse(s["nonoverlapping_candidates"])
