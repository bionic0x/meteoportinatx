import sys
import json
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from xema_icgc_decode import point, CRS

def sample():
    return {"type":"FeatureCollection","name":"layer","crs":{"properties":{"name":CRS}},"features":[{"type":"Feature","geometry":{"type":"Point","coordinates":[1.86639,42.38603]},"properties":{"x":"1.86639","y":"42.38603","Elevació":"1095.964"}}]}

class Decode(unittest.TestCase):
    def test_numeric(self):
        self.assertAlmostEqual(point(json.dumps(sample()).encode(),"layer",42.38603,1.86639)["elevation_m"],1095.964)
    def test_bad_values(self):
        for v in ("NaN","-9999",True,"red"):
            d=sample();d["features"][0]["properties"]["Elevació"]=v
            with self.assertRaises(ValueError):point(json.dumps(d).encode(),"layer",42.38603,1.86639)
    def test_wrong_layer_crs_and_displacement(self):
        with self.assertRaises(ValueError):point(json.dumps(sample()).encode(),"other",42.38603,1.86639)
        d=sample();d["crs"]["properties"]["name"]="EPSG:4326"
        with self.assertRaises(ValueError):point(json.dumps(d).encode(),"layer",42.38603,1.86639)
        with self.assertRaises(ValueError):point(json.dumps(sample()).encode(),"layer",42.4,1.86639)
