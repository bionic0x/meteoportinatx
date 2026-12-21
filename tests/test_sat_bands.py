import unittest
from importlib.util import find_spec
from scripts.sat_h10_surface import observed,shortwave


class Surface(unittest.TestCase):
    def test_gate(self):
        day='2026-04-15'
        a={'cells':100,'common':30,'MOD10A1':{'albedo':.81,'albedo_n':73},
           'MYD10A1':{'albedo':.75,'albedo_n':70}}
        data={day:{'andorra':a}}
        self.assertAlmostEqual(shortwave(observed(data,day,'andorra'),100)['delta'],2)
        self.assertIsNone(shortwave(observed(data,'2026-04-16','andorra'),100))
        a['common']=5
        self.assertIsNone(observed(data,day,'andorra')['albedo'])
        a['common']=30
        a['MYD10A1']['albedo']=.28
        self.assertEqual(observed(data,day,'andorra')['reason'],'disagreement')

    @unittest.skipUnless(find_spec('numpy'),'needs numpy')
    def test_common_and_qa(self):
        import numpy as np
        from scripts.sat_bands import common,albedo
        a=(np.array([0,5,20,255]),np.array([0,1,2,0]),np.array([50,70,80,40]))
        b=(np.array([78,0,20,40]),np.array([0,1,1,1]),None)
        region=np.ones(4,bool)
        self.assertEqual(common(region,[a,b]),[4,2,[1,1]])
        self.assertEqual(albedo(region,a),[4,1,.7])
        self.assertIsNone(common(~region,[a,b])[2])
