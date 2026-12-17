import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_snowpack_validation import score

class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.base=dict(domain="test",sample_id="p",event_id="e",target="depth",unit="cm",
                       valid_at="2026-12-17T00:00:00Z",evidence_sha256="a"*64)
        self.f=[dict(self.base,model=m,value=v,issued_at="2026-12-16T00:00:00Z",
                     captured_at="2026-12-16T00:10:00Z",config_sha256="b"*64)
                for m,v in [("H9",20),("H10",29)]]
        self.o=dict(self.base,value=30,uncertainty=1,qc="PASS",kind="instrumental",source="synthetic test",
                    available_at="2026-12-17T00:05:00Z",captured_at="2026-12-17T00:10:00Z")
    def test_paired_metrics(self):
        r=score(self.f,[self.o])
        self.assertEqual(r["pairs"],1)
        self.assertEqual(r["strata"][0]["delta_mae_h10_minus_h9"],-9)
        self.assertFalse(r["scientific_skill_verified"])
    def test_missing_comparator(self):
        self.assertEqual(score(self.f[:1],[self.o])["pairs"],0)
    def test_late_forecast(self):
        self.f[1]["captured_at"]=self.o["captured_at"]
        self.assertEqual(score(self.f,[self.o])["pairs"],0)
    def test_ambiguous_label(self):
        self.assertEqual(score(self.f,[self.o,self.o])["pairs"],0)
    def test_duplicate_forecast(self):
        with self.assertRaises(ValueError):
            score(self.f+[self.f[0]],[self.o])
    def test_operator_not_measurement(self):
        self.o["kind"]="operator_report"
        with self.assertRaises(ValueError):
            score(self.f,[self.o])
    def test_interval(self):
        self.f[1]["interval"]=[28,32]
        r=score(self.f,[self.o])
        self.assertEqual(r["strata"][0]["models"]["H10"]["empirical_coverage"],1)
    def test_no_data(self):
        self.assertEqual(score([],[])["strata"],[])
    def test_unit(self):
        self.o["unit"]="mm"
        with self.assertRaises(ValueError):
            score(self.f,[self.o])
