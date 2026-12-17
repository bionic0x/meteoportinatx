import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import ledger_a1_probabilistic as p  # noqa: E402


class ProperScores(unittest.TestCase):
    def test_crps(self):
        self.assertAlmostEqual(p.crps([0,2],1),0.5)
        self.assertEqual(p.crps([3,3],3),0)

    def test_brier_common(self):
        r=p.scores([{"pair_id":"a","members":[0,2],"observed":2,"reference_probability":0.0},
                    {"pair_id":"b","members":[2,2],"observed":0}],1,2)
        self.assertEqual(r["n"],2)
        self.assertEqual(r["Brier"],0.625)
        self.assertEqual(r["BSS"],0.75)
        self.assertEqual(r["n_reference_common"],1)
        self.assertIsNone(p.scores([],1,2)["CRPS"])

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            p.crps([1,None],1)
        with self.assertRaises(ValueError):
            p.scores([{"pair_id":"a","members":[1],"observed":1}],1,2)
