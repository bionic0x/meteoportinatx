import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_fgc_report import URL,parse_probe


class TestFgcReport(unittest.TestCase):
    def probe(self,extra=()):
        return {"url":URL,"semantic":"diagnostic_only_not_parsed","http_status":200,
                "retrieved_at":"2026-12-17T08:51:34.981Z","public_report_snippets":[
                    "Abierto | Conexión La Molina - Masella | Telecabina Cadí-Moixeró | Pistas | 5 / 67",
                    "5 / 67 | Km esquiables | 7 / 71 | Remontes | 4 / 16",
                    "7 / 71 | Remontes | 4 / 16 | ESPESOR DE NIEVE | 20 cm mín - 35 cm màx",
                    "4 / 16 | ESPESOR DE NIEVE | 20 cm mín - 35 cm màx | CALIDAD DE LA NIEVE | Dura",
                    *extra]}

    def parse(self,p):
        return parse_probe(json.dumps(p).encode())

    def test_real_probe(self):
        r=self.parse(self.probe())
        self.assertEqual(r["report"]["km_open_declared"],7)
        self.assertEqual(r["report"]["pistes_total_declared"],67)
        self.assertEqual(r["report"]["depth_max_cm"],35)
        self.assertIsNone(r["report"]["link_state"])
        self.assertIsNone(r["operator_observed_at"])
        self.assertIsNone(r["report"]["report_date"])

    def test_conflict(self):
        self.assertIsNone(self.parse(self.probe(["Km esquiables | 8 / 71"]))["report"])

    def test_placeholders(self):
        p=self.probe()
        p["public_report_snippets"]=["Pistas | - | Km esquiables | - | Remontes | -"]
        self.assertIsNone(self.parse(p)["report"])

    def test_http_failure(self):
        p=self.probe()
        p["http_status"]=503
        self.assertIsNone(self.parse(p)["report"])
