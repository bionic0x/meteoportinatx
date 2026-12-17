import hashlib
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_reports import parse
from alp_resort_history import normalize,history

class HistoryTests(unittest.TestCase):
    def row(self,day=17,km=20,stamp="2026-12-17T09:00:00Z"):
        raw=f"<p>Previsión para el jueves {day} de diciembre de 2026 {km} km esquiables 10 pistas abiertas 5 remontes en funcionamiento 20-40 cm</p>".encode()
        rec=dict(domain="masella",source_url="https://www.masella.com/es/infoneu",
                 retrieved_at=stamp,raw_sha256=hashlib.sha256(raw).hexdigest(),
                 report=parse("masella",raw.decode()))
        return normalize(rec,raw)
    def test_normalize(self):
        r=self.row()
        self.assertEqual(r["values"]["km_open_declared"],20)
        self.assertFalse(r["instrumental_measurement"])
    def test_change(self):
        h=history([self.row(16,10,"2026-12-16T09:00:00Z"),self.row()])
        self.assertEqual(h["daily"][1]["delta"]["km_open_declared"],10)
    def test_gap(self):
        h=history([self.row(15,10),self.row()])
        self.assertIsNone(h["daily"][1]["delta"])
    def test_revisions(self):
        h=history([self.row(),self.row(17,25,"2026-12-17T12:00:00Z")])
        self.assertEqual(len(h["daily"][0]["revisions"]),2)
        self.assertEqual(h["daily"][0]["selected"]["values"]["km_open_declared"],25)
    def test_ambiguous(self):
        h=history([self.row(),self.row(17,25)])
        self.assertIsNone(h["daily"][0]["selected"])
    def test_duplicate(self):
        r=self.row()
        self.assertEqual(len(history([r,r])["daily"][0]["revisions"]),1)
    def test_undated(self):
        r=self.row()
        r["report_date"]=None
        self.assertEqual(len(history([r])["undated"]),1)
    def test_empty(self):
        self.assertEqual(history([])["daily"],[])
