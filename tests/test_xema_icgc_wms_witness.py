import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from xema_icgc_wms_witness import point_params, capabilities

class Contract(unittest.TestCase):
    def test_axis_and_center(self):
        p=point_params(42.38603,1.86639,"test","text/plain")
        a,b,c,d=map(float,p["BBOX"].split(","))
        self.assertAlmostEqual((a+c)/2,42.38603)
        self.assertAlmostEqual((b+d)/2,1.86639)
        self.assertEqual((p["I"],p["J"],p["WIDTH"],p["HEIGHT"]),(10,10,21,21))
    def test_capabilities_inheritance(self):
        raw=b'<WMS_Capabilities xmlns="http://www.opengis.net/wms" version="1.3.0"><Capability><Request><GetFeatureInfo><Format>text/plain</Format></GetFeatureInfo></Request><Layer queryable="1"><CRS>EPSG:4326</CRS><Layer><Name>x</Name></Layer><Layer queryable="0"><Name>y</Name></Layer></Layer></Capability></WMS_Capabilities>'
        fmt,layers,_=capabilities(raw)
        self.assertEqual(fmt,["text/plain"])
        self.assertTrue(layers["x"]["queryable"])
        self.assertTrue(layers["x"]["epsg4326"])
        self.assertFalse(layers["y"]["queryable"])
    def test_reject_exception(self):
        with self.assertRaises(ValueError):capabilities(b'<ServiceExceptionReport/>')
