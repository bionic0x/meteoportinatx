import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
HAS_LIBS=importlib.util.find_spec('pyproj') is not None
if HAS_LIBS:
    import li_fci_geometry_shadow as v

TEST_CRS='+proj=geos +h=35785831 +lon_0=0 +sweep=y +ellps=WGS84 +units=m +no_defs'


@unittest.skipUnless(HAS_LIBS,'optional scientific dependency; required in dedicated CI')
class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.g=v.Geometry(TEST_CRS)

    def test_nadir_surface(self):
        x,y=self.g.xy(0,0)
        self.assertAlmostEqual(self.g.area(x,y,2000,2000)/4e6,1,places=5)

    def test_off_nadir_area_increases(self):
        x,y=self.g.xy(1.51803,39.11365)
        self.assertGreater(self.g.area(x,y,2000,2000),4e6)
        self.assertLess(abs(self.g.area(x,y,2000,2000,8)-self.g.area(x,y,2000,2000,16)),1)

    def test_nadir_no_parallax(self):
        r=self.g.parallax(0,0,12000)
        self.assertLess(r['shift_m'],.001)

    def test_height_sensitivity_northern_site(self):
        p=[self.g.parallax(1.51803,39.11365,h) for h in (8000,12000,16000)]
        self.assertTrue(p[0]['shift_m']<p[1]['shift_m']<p[2]['shift_m'])
        self.assertTrue(all(x['lat']<39.11365 for x in p))
        self.assertTrue(all(abs(x['height_residual_m'])<.01 for x in p))

    def test_zero_height(self):
        self.assertEqual(self.g.parallax(1.5,39,0)['shift_m'],0)

    def test_outside_disk_and_bad_height(self):
        for lon,lat,h in [(180,0,12000),(0,91,12000),(0,0,-1),(0,0,30000)]:
            with self.assertRaises(ValueError):self.g.parallax(lon,lat,h)

    def test_pixel_outside_disk(self):
        with self.assertRaises(ValueError):self.g.area(1e8,0,2000,2000)

    def test_reject_other_crs(self):
        with self.assertRaises(ValueError):v.Geometry('EPSG:3857')

    def test_no_promotion(self):
        r=v.diagnostic(TEST_CRS,1.5,39,2000,2000,[8000,12000,16000])
        self.assertFalse(r['local_exposure_verified'])
        self.assertFalse(r['li_parallax_applied'])
        self.assertFalse(r['operational'])
        self.assertIsNone(r['physical_flash_density'])


if __name__=='__main__':unittest.main()
