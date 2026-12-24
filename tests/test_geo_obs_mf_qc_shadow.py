"""Unit checks for the research-only French QC adapter."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location("geo_obs_mf_qc_shadow", Path(__file__).resolve().parents[1] / "scripts" / "geo_obs_mf_qc_shadow.py")
MF = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MF)


class TestMeteoFranceQC(unittest.TestCase):
    def test_native_semantics(self):
        MF.self_test()

    def test_no_admission(self):
        for v in MF.VARIABLES:
            for q in ("0", "1", "2", "9", "", "8"):
                self.assertFalse(MF.classify("0", q, v)["ledger_eligible"])

    def test_missing_not_zero(self):
        self.assertIsNone(MF.classify("", "1", "RR1")["value"])
        self.assertEqual(MF.classify("0", "1", "RR1")["value"], 0)

    def test_reject_unsupported(self):
        with self.assertRaises(ValueError):
            MF.classify("0", "1", "unknown")
        with self.assertRaises(ValueError):
            MF.classify(0, "1", "T")
