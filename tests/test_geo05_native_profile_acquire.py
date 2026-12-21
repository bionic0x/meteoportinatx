import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_native_profile_acquire import catalogue_ids,verify_description,ordered

class ProfilePreflight(unittest.TestCase):
    def test_exact_cycle(self):
        raw=b'<wcs:Capabilities xmlns:wcs="http://www.opengis.net/wcs/2.0"><wcs:CoverageId>field___cycle</wcs:CoverageId></wcs:Capabilities>'
        self.assertEqual(catalogue_ids(raw),{"field___cycle"})
        with self.assertRaises(ValueError):catalogue_ids(b'<error/>')

    def test_advertised_heights(self):
        raw=b'''<w:CoverageDescriptions xmlns:w="http://www.opengis.net/wcs/2.0" xmlns:r="http://www.opengis.net/gml/3.3/rgrid"><w:CoverageDescription><w:CoverageId>field___cycle</w:CoverageId><r:GeneralGridAxis><r:gridAxesSpanned>height</r:gridAxesSpanned><r:coefficients>10 20 35</r:coefficients></r:GeneralGridAxis><r:GeneralGridAxis><r:gridAxesSpanned>time</r:gridAxesSpanned><r:coefficients>0 3600</r:coefficients></r:GeneralGridAxis></w:CoverageDescription></w:CoverageDescriptions>'''
        self.assertTrue(verify_description(raw,"field___cycle",{10,35})["lead0"])
        with self.assertRaises(ValueError):verify_description(raw,"field___cycle",{2})
        with self.assertRaises(ValueError):verify_description(raw,"different",{10})

    def test_pilot_order(self):
        p={"requests":[{"height_agl_m":10}]*96+[{"height_agl_m":None}]*2+[{"height_agl_m":2}]*6}
        self.assertEqual(len(ordered(p,8)),8)
        self.assertTrue(all(x["height_agl_m"] in (None,2) for x in ordered(p,8)))
        self.assertEqual(len(ordered(p,104)),104)
        with self.assertRaises(ValueError):ordered(p,9)
