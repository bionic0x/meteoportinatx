"""Family weighting must reject invalid verification data as a whole."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pirineo_meta import _normalize_weights  # noqa: E402


class TestFamilySkill(unittest.TestCase):
    def test_bad_evidence_falls_back_for_every_family(self):
        valid = {"n_valid_days": 30, "brier": .25}
        invalid = [None, {}, {"n_valid_days": 30}, {"brier": .1}]
        invalid += [dict(valid, brier=b) for b in (-.1, 1.1, None, "0.1", False, float("nan"), float("inf"))]
        invalid += [dict(valid, n_valid_days=d) for d in (29, 30.5, True, None, "30")]
        for item in invalid:
            with self.subTest(item=item):
                self.assertEqual(_normalize_weights(["a", "b"], {"a": item, "b": valid}), {"a": .5, "b": .5})

    def test_valid_weights_preserve_ratio_and_cap(self):
        def weights(x, y):
            return _normalize_weights(["a", "b"], {
                "a": {"n_valid_days": 30, "brier": x},
                "b": {"n_valid_days": 31, "brier": y},
            })
        self.assertAlmostEqual(weights(.18, .28)["a"], .6)
        self.assertAlmostEqual(weights(0, 1)["a"], .65)
        self.assertAlmostEqual(sum(weights(0, 1).values()), 1)
        self.assertEqual(_normalize_weights([]), {})
