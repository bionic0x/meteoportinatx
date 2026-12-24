import unittest
try:
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "requires numpy")
class NativePairs(unittest.TestCase):
    def test_weights(self):
        from scripts.sat_snow_pairs import overlaps
        for n,m in ((4,4),(5,4),(4,5)):
            weights = overlaps(n,m)
            np.testing.assert_allclose(weights.sum(1),1/n**2)
            np.testing.assert_allclose(weights.sum(0),1/m**2)
            np.testing.assert_allclose(weights.T,overlaps(m,n))

    def test_partial(self):
        from scripts.sat_snow_pairs import compare
        x = np.zeros((1,25))
        y = np.zeros((1,16))
        qa = np.full_like(x,255)
        a,b = (x,qa,(0,0)),(y,y,(0,0))
        mask = np.array([True])
        self.assertIsNone(compare(a,b,mask)["partial"]["left1"])
        qa[0,0]=0
        x[0,0]=30
        result=compare(a,b,mask)
        self.assertAlmostEqual(result["partial"]["coverage"],.04)
        self.assertEqual(result["partial"]["different1"],1)
        self.assertEqual(result["partial"]["different40"],0)
        self.assertIsNone(result["complete"]["left1"])
        with self.assertRaises(ValueError):
            compare(a,(y,y,(1,0)),mask)
