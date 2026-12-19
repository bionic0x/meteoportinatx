"""Synthetic-only spatial tests; no observation archive or forecast ledger writes."""
import unittest
try:
    import numpy as np
    from affine import Affine
    from shapely.geometry import box, Polygon
    import pyproj  # noqa: F401
    import rasterio  # noqa: F401
    HAS_GEO=True
except ImportError:
    HAS_GEO=False
from scripts.geo_obs_spatial_extractor import extract_synthetic, decode_candidate
from scripts.geo_obs_semantic_validator import validate_ledger_pair

@unittest.skipUnless(HAS_GEO,"optional spatial dependencies; dedicated E2 CI installs them")
class SpatialTests(unittest.TestCase):
    def run_grid(self,values,geom,layer="FSCOG",**kwargs):
        a=np.array(values,dtype=np.uint8)
        return extract_synthetic(a,kwargs.pop("transform",Affine(20,0,0,0,-20,40)),
                                 kwargs.pop("raster_crs","EPSG:32631"),geom,
                                 kwargs.pop("geometry_crs","EPSG:32631"),
                                 layer=layer,qc_valid=kwargs.pop("qc_valid",np.ones(a.shape,dtype=bool)),
                                 fixture_id="synthetic:test",**kwargs)
    def test_exact_partial_pixel(self):
        r=self.run_grid([[100,0],[205,100]],box(10,20,40,40))
        self.assertAlmostEqual(r["total_area_m2"],600)
        self.assertAlmostEqual(r["valid_area_m2"],600)
        self.assertAlmostEqual(r["value_mean"],100/3)
        self.assertEqual(r["value_median"],0)
    def test_mask_and_outside_denominator(self):
        r=self.run_grid([[100,205],[255,50]],box(0,0,60,40),
                        qc_valid=np.array([[True,True],[True,False]]))
        self.assertEqual(r["total_area_m2"],2400)
        self.assertEqual(r["outside_grid_area_m2"],800)
        self.assertEqual(r["valid_area_m2"],400)
        self.assertEqual(r["excluded_area_m2"],{"cloud_shadow":400,"nodata":400,"qa_rejected":400})
        self.assertEqual(r["coverage_diagnostic"],"LOW_COVERAGE")
    def test_disjoint_no_silent_zero(self):
        r=self.run_grid([[100]],box(100,100,120,120))
        self.assertEqual(r["valid_area_m2"],0)
        self.assertIsNone(r["value_mean"])
        self.assertEqual(r["outside_grid_area_m2"],400)
    def test_polygon_hole(self):
        p=Polygon([(0,0),(40,0),(40,40),(0,40)],holes=[[(10,10),(30,10),(30,30),(10,30)]])
        r=self.run_grid([[100,100],[100,100]],p)
        self.assertEqual(r["total_area_m2"],1200)
        self.assertEqual(r["valid_area_m2"],1200)
    def test_native_sar_codes_separate(self):
        r=self.run_grid([[110,125],[200,220]],box(0,0,40,40),layer="WSM")
        self.assertEqual(r["wet_snow_over_sector_pct"],50)
        self.assertIsNone(r["wet_snow_over_snowpack_pct"])
        self.assertIsNone(r["detected_dry_snow_area_m2"])
        self.assertEqual(r["excluded_area_m2"]["radar_geometry"],400)
        w=self.run_grid([[110,115],[120,200]],box(0,0,40,40),layer="SSC")
        self.assertAlmostEqual(w["wet_snow_over_sector_pct"],100/3)
        self.assertEqual(w["wet_snow_over_snowpack_pct"],50)
        self.assertEqual(decode_candidate("SSC",125),"unknown_code")
        self.assertEqual(decode_candidate("WSM",115),"unknown_code")
    def test_gfsc_stale_and_heterogeneous(self):
        r=self.run_grid([[100,50],[100,0]],box(0,0,40,40),layer="GF",
                        age_hours=[[0,36],[49,-1]],regime="active")
        self.assertEqual(r["valid_area_m2"],800)
        self.assertEqual(r["excluded_area_m2"],{"stale_age":400,"unknown_or_future_age":400})
        self.assertEqual(r["value_mean"],75)
        self.assertEqual(r["source_age_max_h"],36)
        self.assertEqual(r["at_spread_h"],36)
        self.assertEqual(r["temporal_diagnostic"],"TEMPORALLY_HETEROGENEOUS")
    def test_crs_mismatch_and_geographic_rejected(self):
        for kwargs in ({"geometry_crs":"EPSG:4326"},{"raster_crs":"EPSG:4326","geometry_crs":"EPSG:4326"}):
            with self.assertRaises(ValueError):
                self.run_grid([[100]],box(0,0,20,20),**kwargs)
    def test_fixture_tiff_and_ledger_rejection(self):
        from rasterio.io import MemoryFile
        t=Affine(20,0,500000,0,-20,4700000)
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",height=1,width=2,count=1,dtype="uint8",crs="EPSG:32631",transform=t) as ds:
                ds.write(np.array([[0,100]],dtype=np.uint8),1)
            with mem.open() as ds:
                r=extract_synthetic(ds.read(1),ds.transform,ds.crs,box(500000,4699980,500040,4700000),"EPSG:32631",
                                    layer="FSCOG",qc_valid=np.ones((1,2),dtype=bool),fixture_id="synthetic:memoryfile")
        self.assertEqual(r["value_mean"],50)
        self.assertEqual(r["observation_class"],"synthetic_test")
        self.assertIs(r["is_synthetic"],True)
        self.assertIs(r["ledger_eligible"],False)
        self.assertEqual(r["qc_flag"],"UNKNOWN")
        issues=validate_ledger_pair(r,"2026-12-18T12:00:00Z","2026-12-18T13:00:00Z")
        self.assertIn("PAIR_OBSERVATION_CLASS_REJECTED",{x.code for x in issues})

if __name__=="__main__":
    unittest.main()
