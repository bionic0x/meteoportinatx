import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_grandvalira_partition_replay import flux


class PartitionReplayTests(unittest.TestCase):
    def setUp(self):
        self.sky={"open_tilted_view":1.,"visible_view":{"5000_linear":.8,"10000_linear":.7}}
        self.geo=(.5,.5,{"5000_linear":.25,"10000_linear":.2})

    def test_components(self):
        p=flux(100,60,40,120,self.geo,self.sky)
        self.assertEqual(p,(100.,70.,62.,52.,0.))

    def test_diffuse_only_and_night(self):
        self.assertEqual(flux(100,0,100,0,self.geo,self.sky)[:4],(100.,100.,80.,70.))
        self.assertEqual(flux(0,0,0,0,(0,0,{}),self.sky),(0.,)*5)

    def test_low_sun_guard(self):
        self.assertIsNone(flux(100,60,40,120,(.01,.5,{}),self.sky))
        self.assertIsNone(flux(100,60,40,120,(0,.5,{}),self.sky))
