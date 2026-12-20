from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from alp_selection_audit import audit

T = datetime(2026,12,5,tzinfo=timezone.utc)
H = timedelta(hours=1)
CUTOFF = T+100*H


def row(i, **kwargs):
    r = dict(station="ZD", start=T+i*H, issued=T-H, M0=0., M1=1.,
             M2=2., M2_1650=2., M3=None, target=2., qc="V",
             qc_received=T+(i+50)*H)
    r.update(kwargs)
    return r


class SelectionAuditTests(unittest.TestCase):
    def test_strict_reject_includes_shadow_recovery_and_both_reject(self):
        rows = [row(0), row(1,M2=None,target=5.), row(2,M2=None,M2_1650=None,target=9.)]
        out = audit(rows,[("ZD",T+i*H) for i in range(3)],CUTOFF)["overall"]
        self.assertEqual(out["strict_rejected"]["expected"],2)
        self.assertEqual(out["strict_rejected"]["baseline_common_n"],2)
        self.assertEqual(out["strict_rejected"]["baseline"]["M0"]["mae"],7.)
        self.assertEqual(out["rejected_minus_accepted_mae"]["M0"],5.)
        self.assertEqual(out["groups"]["SHADOW_ONLY"]["expected"],1)
        self.assertFalse(out["selection_bias_established"])

    def test_expected_missing_not_hidden(self):
        out = audit([row(0)],[("ZD",T),("DP",T)],CUTOFF)
        self.assertEqual(out["overall"]["total"]["expected"],2)
        self.assertEqual(out["overall"]["total"]["available"]["M2"],1)
        self.assertEqual(out["by_station"]["DP"]["groups"]["FORECAST_ROW_MISSING"]["expected"],1)

    def test_no_mature_targets_no_error_claim(self):
        rows = [row(0,qc="T"), row(1,M2=None,qc_received=T+2*H),
                row(2,M2=None,qc_received=CUTOFF+H)]
        out = audit(rows,[("ZD",T+i*H) for i in range(3)],CUTOFF)["overall"]
        self.assertEqual(out["total"]["eligible_targets"],0)
        self.assertIsNone(out["rejected_minus_accepted_mae"]["M0"])
        self.assertEqual(out["total"]["target_states"]["NOT_MATURE"],1)
        self.assertEqual(out["total"]["target_states"]["QC_NOT_CERTIFIED"],1)
        self.assertEqual(out["total"]["target_states"]["QC_RECEIPT_UNAVAILABLE"],1)

    def test_baseline_requires_common_support(self):
        out = audit([row(0,M1=None)],[("ZD",T)],CUTOFF)["overall"]["total"]
        self.assertEqual(out["eligible_targets"],1)
        self.assertEqual(out["baseline_common_n"],0)
        self.assertIsNone(out["baseline"]["M0"])

    def test_reject_duplicate_and_nonprospective(self):
        with self.assertRaises(ValueError):
            audit([row(0),row(0)],[("ZD",T)],CUTOFF)
        with self.assertRaises(ValueError):
            audit([row(0,issued=T)],[("ZD",T)],CUTOFF)
        with self.assertRaises(ValueError):
            audit([], [("ZD",T),("ZD",T)],CUTOFF)
