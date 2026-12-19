import sys
import tempfile
from datetime import datetime, timedelta, timezone
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_snowpack_validation import audit_receipts, register, restore_receipt, score
from alp_validation import archive, canonical, sha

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


class ReceiptAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.evidence = b"synthetic evidence"
        self.configuration = b"synthetic configuration"
        self.e = archive(self.root, self.evidence)
        self.c = archive(self.root, self.configuration)
        base = dict(domain="test", sample_id="p", event_id="e", target="depth",
                    unit="cm", valid_at="2026-12-17T00:00:00Z", evidence_sha256=self.e)
        self.f = dict(base, model="H9", value=20, issued_at="2026-12-16T00:00:00Z",
                      captured_at="2026-12-16T00:10:00Z", config_sha256=self.c)
        self.o = dict(base, value=30, uncertainty=1, qc="PASS", kind="instrumental",
                      source="synthetic test", available_at="2026-12-17T00:05:00Z",
                      captured_at="2026-12-17T00:10:00Z")

    def receipt(self, kind, record):
        return archive(self.root, canonical(
            {"schema": "alp-snow-validation-receipt/1", "kind": kind, "record": record}))

    def test_exact_bytes_not_independent_time(self):
        r = audit_receipts(self.root, [self.receipt("forecast", self.f),
                                       self.receipt("observation", self.o)])
        self.assertEqual((r["forecasts"], r["observations"]), (1, 1))
        self.assertTrue(r["local_byte_integrity_verified"])
        for flag in ("independent_prospective_time_verified", "remote_readback_verified",
                     "spatial_support_verified", "prospective_scoring_ready",
                     "scientific_skill_verified", "operational_release_ready"):
            self.assertFalse(r[flag])

    def test_corrupt_evidence(self):
        d = self.receipt("forecast", self.f)
        (self.root / "objects" / self.e[:2] / self.e).write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            restore_receipt(self.root, d)

    def test_missing_configuration(self):
        d = self.receipt("forecast", self.f)
        (self.root / "objects" / self.c[:2] / self.c).unlink()
        with self.assertRaisesRegex(ValueError, "missing or unreadable"):
            restore_receipt(self.root, d)

    def test_late_forecast(self):
        d = self.receipt("forecast", dict(self.f, captured_at=self.f["valid_at"]))
        with self.assertRaisesRegex(ValueError, "not prospective"):
            restore_receipt(self.root, d)

    def test_duplicate_digest(self):
        d = self.receipt("forecast", self.f)
        with self.assertRaisesRegex(ValueError, "duplicate receipt digest"):
            audit_receipts(self.root, [d, d])

    def test_duplicate_identity_distinct_bytes(self):
        d = self.receipt("forecast", self.f)
        other = self.receipt("forecast", dict(self.f, value=25))
        with self.assertRaisesRegex(ValueError, "duplicate or ambiguous"):
            audit_receipts(self.root, [d, other])

    def test_ambiguous_observation(self):
        d = self.receipt("observation", self.o)
        other = self.receipt("observation", dict(self.o, value=31))
        with self.assertRaisesRegex(ValueError, "duplicate or ambiguous"):
            audit_receipts(self.root, [d, other])

    def test_noncanonical_receipt(self):
        d = archive(self.root, b" " + canonical(
            {"schema": "alp-snow-validation-receipt/1", "kind": "forecast", "record": self.f}))
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            restore_receipt(self.root, d)

    def test_empty_and_invalid_digest(self):
        self.assertFalse(audit_receipts(self.root, [])["local_byte_integrity_verified"])
        with self.assertRaisesRegex(ValueError, "invalid"):
            restore_receipt(self.root, "../invalid")

    def test_register_configuration(self):
        now = datetime.now(timezone.utc)
        record = dict(self.f, issued_at=(now - timedelta(minutes=5)).isoformat(),
                      valid_at=(now - timedelta(minutes=5) + timedelta(hours=24)).isoformat())
        (self.root / "objects" / self.c[:2] / self.c).unlink()
        d = register(self.root, "forecast", record, self.evidence,
                     configuration=self.configuration)
        self.assertTrue(restore_receipt(self.root, d)["local_byte_integrity_verified"])
        with self.assertRaisesRegex(ValueError, "configuration hash mismatch"):
            register(self.root, "forecast", record, self.evidence, configuration=b"wrong")
