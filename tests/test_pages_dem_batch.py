import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pirineo as p
import pirineo_atmos as a


class PagesOptimizations(unittest.TestCase):
    def test_batch_reverse_order(self):
        rows = [{"latitude": la, "longitude": lo, "location_id": i,
                 "hourly": {"time": ["2026-12-21T00:00"]}, "hourly_units": {}}
                for i, (la, lo) in enumerate(a.POINTS.values())]
        with patch.dict(os.environ, {"METEO_ATMOS_BATCH": "1"}), patch.object(a.physics, "get_json", return_value=rows[::-1]) as get:
            self.assertEqual(set(a.fetch_profiles()), {"norte", "sur"})
            self.assertEqual(get.call_count, 1)
            self.assertEqual(get.call_args.kwargs["timeout"], 30)

    def test_batch_rejects_bad_identity(self):
        row = {"latitude":42.62,"longitude":1.80,"location_id":1,"hourly":{"time":["t"]}}
        with patch.object(a.physics, "get_json", return_value=[row]):
            with self.assertRaises(ValueError):
                a.fetch_profiles_batch()

    def test_semantic_fingerprint(self):
        sig = p.pages_dem_signature()
        self.assertEqual(len(sig), 64)
        self.assertEqual(sig, p.pages_dem_signature())
        with patch.object(p, "DEM_ZOOM", p.DEM_ZOOM + 1):
            self.assertNotEqual(sig, p.pages_dem_signature())

    def test_dem_cache_rejects_tampering(self):
        n = round((p.BOX["lat_n"]-p.BOX["lat_s"])/p.DEM_STEP)+1
        m = round((p.BOX["lon_e"]-p.BOX["lon_w"])/p.DEM_STEP)+1
        dem = {"lat_n":p.BOX["lat_n"],"lon_w":p.BOX["lon_w"],"step":p.DEM_STEP,
               "nlat":n,"nlon":m,"rows":[[1000]*m for _ in range(n)],"fuente":f"Terrarium z{p.DEM_ZOOM} test"}
        pois = [{"id":pid,"nombre":name,"lat":la,"lon":lo,"tipo":kind,"zona":zone,
                 "alt_ref":ref,"alt_dem":1000,"desvio_m":1000-ref}
                for pid,name,la,lo,kind,zone,ref in p.POIS]
        from array import array
        dem["_tiles"] = {xy:(256,array("d",[1000.125])*65536) for xy in p.pages_tile_roster()}
        sig = p.pages_dem_signature()
        c = p.seal_pages_dem(dem,pois,sig)
        self.assertEqual(p.verify_pages_dem(c,sig),(dem,pois))
        c["dem"]["rows"][0][0] = 1001
        with self.assertRaises(ValueError):
            p.verify_pages_dem(c,sig)
        dem["rows"][0].pop()
        with self.assertRaises(ValueError):
            p.verify_pages_dem(p.seal_pages_dem(dem,pois,sig),sig)

    def test_exact_fine_tile_roundtrip_and_bounds(self):
        from array import array
        xy=(12,13)
        values=array("d",[1234.125,-0.25,1250.00390625,2500.0])*16384
        with patch.object(p,"pages_tile_roster",return_value={xy}):
            encoded=p.pack_pages_tiles({xy:(256,values)})
            self.assertEqual(p.restore_pages_tiles(encoded)[xy],(256,values))
            with self.assertRaises(ValueError):
                p.restore_pages_tiles({})
            with self.assertRaises(ValueError):
                p.restore_pages_tiles({"12/13":"A"*360004})
