import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_terrain_discrepancy import diagnose, targets


class TerrainDiscrepancy(unittest.TestCase):
    def fixture(self):
        official={k:{"cell":v,"height_m":1000+10*k[1]+2*k[2]} for k,v in targets().items()}
        model={k:{"cell":v["cell"],"height_m":v["height_m"]+20} for k,v in official.items()}
        return model,official

    def test_signed_bias_and_same_support(self):
        a,b=self.fixture()
        r=diagnose(a,b)
        self.assertEqual(r["all"]["n"],100)
        self.assertEqual(r["all"]["mean_m"],20)
        self.assertEqual(r["within_1m"],0)
        self.assertEqual({x["n"] for x in r["alignment_hypotheses"]},{36})
        self.assertEqual(len(r["alignment_hypotheses"]),9)

    def test_grid_identity(self):
        a,b=self.fixture()
        key=next(iter(b));b[key]["cell"]=(0,0)
        with self.assertRaises(ValueError):diagnose(a,b)


if __name__=="__main__":
    unittest.main()
