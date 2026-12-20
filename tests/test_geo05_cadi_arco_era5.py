import sys
import importlib.util
import struct
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo05_cadi_arco_era5 import Array, coverage, decode_time, nearest, TIMES


class FakeReader:
    def read(self,key):
        if key!="field/0.0.0":
            raise ValueError("Unexpected chunk")
        return struct.pack("<4f",0.,1.,2.,3.)


class ArcoTests(unittest.TestCase):
    def test_coverage_and_time(self):
        a={"valid_time_start":"1940-01-01","valid_time_stop":"2026-10-01","valid_time_stop_era5t":"2026-12-01"}
        self.assertEqual(coverage(a),"ERA5T_PRELIMINARY_BY_METADATA")
        a["valid_time_stop"]="2026-11-10"
        self.assertEqual(coverage(a),"ERA5_FINAL_BY_METADATA")
        a["valid_time_stop_era5t"]="2026-11-01"
        with self.assertRaises(ValueError):
            coverage(a)
        self.assertEqual(decode_time(1,{"units":"hours since 2026-11-09 00:00:00"}),TIMES[0])

    @unittest.skipUnless(importlib.util.find_spec("numpy") is not None, "NumPy decoder exercised in dedicated ERA5 workflow")
    def test_chunk_and_missing(self):
        m={"field/.zarray":{"shape":[1,2,2],"chunks":[1,2,2],"dtype":"<f4","order":"C",
                             "zarr_format":2,"compressor":None,"filters":None,"fill_value":None},
           "field/.zattrs":{"_ARRAY_DIMENSIONS":["time","latitude","longitude"]}}
        a=Array(FakeReader(),m,"field",("time","latitude","longitude"))
        self.assertEqual(a.at({"time":0,"latitude":1,"longitude":0}),2)
        self.assertEqual(a.at({"time":0,"latitude":0,"longitude":0}),0)
        m["field/.zarray"]["fill_value"]=2
        a=Array(FakeReader(),m,"field",("time","latitude","longitude"))
        with self.assertRaises(ValueError):
            a.at({"time":0,"latitude":1,"longitude":0})

    def test_nearest(self):
        self.assertEqual(nearest([42.25,42.5],42.29265),0)
        self.assertEqual(nearest([42.25,42.5],42.46605),1)
