import importlib.util
import sys
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
HAS=importlib.util.find_spec("pyproj") is not None
if HAS:
    import ctth_hypotheses as c
    import ctth_historical_replay as replay

@unittest.skipUnless(HAS,"pyproj in dedicated CI")
class Test(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,10,19,tzinfo=timezone.utc)
        self.h=dict(apparent=[1.52,39.11],ctth_height_geometry=[1.51,39.01],
                    product_delta=[1.51,38.63],state="HOLD",selected_correction=None)
    def test_three_positions_kept(self):
        r=c.associate(self.h,[(1,self.t.timestamp(),39.11,1.52)],self.t,self.t+timedelta(minutes=10),True)
        self.assertEqual(r["raw_received_centres"]["apparent"]["10"],1)
        self.assertEqual(r["raw_received_centres"]["product_delta"]["10"],0)
        self.assertIsNone(r["selected_correction"])
        self.assertIsNone(r["lightning_jump"])
    def test_duplicate_and_half_open(self):
        e=(1,self.t.timestamp(),39.11,1.52)
        r=c.associate(self.h,[e,e,(2,self.t.timestamp()+600,39.11,1.52)],self.t,self.t+timedelta(minutes=10),False)
        self.assertEqual(r["distinct_archived_record_keys"],1)
        self.assertFalse(r["transport_complete"])
    def test_conflict(self):
        with self.assertRaises(ValueError):
            c.associate(self.h,[(1,self.t.timestamp(),39.11,1.52),(1,self.t.timestamp(),39.12,1.52)],self.t,self.t+timedelta(minutes=10),True)
    def test_three_geometry_hypotheses(self):
        proj=dict(grid_mapping_name="b'geostationary'",sweep_angle_axis="b'y'",
                  latitude_of_projection_origin="[0.]",longitude_of_projection_origin="[0.]",
                  semi_major_axis="[6378137.]",semi_minor_axis="[6356752.]",
                  inverse_flattening="[298.25722356]",perspective_point_height="[35786400.]")
        vals={k:[[v]*3 for _ in range(3)] for k,v in dict(cloud_top_height=12000,
            cloud_top_temperature=210,delta_longitude=-.01,delta_latitude=-.48,
            quality_status=3,quality_method=1).items()}
        sample=dict(point=[1.52,39.11],meta=dict(mtg_geos_projection=proj,
            x=dict(scale_factor="[-5.5887776e-05]",add_offset="[0.15561952]"),
            y=dict(scale_factor="[5.5887776e-05]",add_offset="[-0.15561952]")),
            samples={"-1":dict(i=2847,j=4700,values=vals),"1":dict(i=2720,j=4700,values=vals)})
        r=c.hypotheses(sample)
        self.assertEqual(r["closest_archived_sample"]["sample_sign"],"-1")
        self.assertEqual(r["closest_archived_sample"]["index_offset"],1)
        self.assertGreater(r["disagreement_km"],30)
        self.assertFalse(r["product_delta_within_height_bound"])
        self.assertEqual(r["product_delta_check"],"EXCEEDS_SCALAR_BOUND")
        self.assertGreater(r["product_shift_km"],r["max_geometric_shift_at_20km_km"]+2)
        self.assertIsNone(r["selected_correction"])

    def test_archive_digest_and_traversal(self):
        import hashlib
        import tempfile
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("safe.json","{}")
            self.assertEqual(replay.archive(p,hashlib.sha256(p.read_bytes()).hexdigest()),{"safe.json":{}})
            with self.assertRaises(ValueError):
                replay.archive(p,"0"*64)
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("../bad.json","{}")
            with self.assertRaises(ValueError):
                replay.archive(p,hashlib.sha256(p.read_bytes()).hexdigest())

    def test_scalar(self):
        self.assertEqual(c.scalar("[35786400.]"),35786400)
        with self.assertRaises(ValueError):
            c.scalar("[1 2]")
    def test_missing_support_never_promoted(self):
        r=c.associate(self.h,[],self.t,self.t+timedelta(minutes=10),False)
        self.assertFalse(r["local_exposure_verified"])
        self.assertFalse(r["ledger_eligible"])
        self.assertIsNone(r["physical_flash_density"])

if __name__=="__main__":
    unittest.main()
