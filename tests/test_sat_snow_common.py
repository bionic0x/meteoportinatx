import unittest
try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "requires numpy")
class CommonSnow(unittest.TestCase):
    def grids(self):
        from scripts.sat_snow_common import aggregate
        return [aggregate([np.full((f,f),50), np.zeros((f,f)),
                           np.full((f,f),60) if f==4 else None], (450*f,84*f), f)
                for f in (5,4,4)]

    def test_common_and_missing(self):
        from scripts.sat_snow_common import compare
        g = self.grids()
        box = (1,42,3,43)
        result = compare(g,box)
        self.assertEqual(result["common"],1)
        self.assertEqual(result["MOD10A1"]["albedo"],.6)
        g[0][1][0,0]=False
        result = compare(g,box)
        self.assertEqual(result["common"],0)
        self.assertIsNone(result["MOD10A1"]["albedo"])
        self.assertIsNone(result["MYD10A1"]["detected"])

    def test_mask_and_alignment(self):
        from scripts.sat_snow_common import aggregate
        a = np.zeros((5,5))
        self.assertEqual(aggregate([a,a,None],(0,0),5)[2][0,0],0)
        a[0,0]=255
        self.assertFalse(aggregate([a,a,None],(0,0),5)[1][0,0])
        with self.assertRaises(ValueError):
            aggregate([a,a,None],(1,0),5)
