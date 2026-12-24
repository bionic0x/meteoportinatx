import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arome_wcs_geo05_native_adapter import screen_pair,scenario,url,CYCLE
def row(lead,tw,wind):
    return {"candidate":"node/1","grid":"001","cell":(42.5,1.7),"cycle":CYCLE,"lead_h":lead,"qc":{"state":"VALID","tw_qc_k":tw+273.15},"wind_ms":wind}
class Contract(unittest.TestCase):
    def test_gate(self):
        self.assertEqual(screen_pair(row(0,-3,3),row(1,-3,3),-2,6),"SAMPLED_ELIGIBLE")
        self.assertEqual(screen_pair(row(0,-3,None),row(1,-3,3),-2,6),"UNKNOWN")
        self.assertEqual(screen_pair(row(0,-3,7),row(1,-1,3),-2,6),"WARM_AND_WIND")
        with self.assertRaises(ValueError):screen_pair(row(0,-3,3),row(2,-3,3),-2,6)
    def test_fixture(self):
        d=scenario([row(0,-5,2),row(1,-5,2),row(2,-5,None)],-4,6)
        self.assertEqual(d["hours"][0]["water_m3"],10)
        self.assertEqual(d["hours"][1]["water_m3"],0)
        self.assertFalse(d["operational"])
    def test_height(self):
        self.assertIn("height%2810%29",url("001","wind",10,0,CYCLE))
        with self.assertRaises(ValueError):url("001","wind",2,0,CYCLE)
