"""Synthetic A1.3b guards (no downloads / no skill claims)."""
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import nwp_station_residual as r  # noqa: E402

DOC={"modelo":{"U_ref_ms":14}}
SAMPLE={"p_oro_mmh":[3.0]*16,"p_oro_residual_mmh":[1.5]*16}


class Residual(unittest.TestCase):
    def test_existing_variant_c(self):
        val,status=r.corrected_rr(2,270,14,3000,850,1600,1784,100,SAMPLE,DOC)
        self.assertEqual(status,"EXPERIMENTAL_C")
        self.assertEqual(val,2.5)

    def test_no_below_surface_or_barrier_or_missing(self):
        for inputs, expected in [
            ((2,270,14,1500,850,1600,1784,100),"BELOW_SURFACE"),
            ((2,270,14,3000,690,1600,1784,100),"BELOW_SURFACE"),
            ((2,270,14,3000,850,1600,1784,300),"BARRIER_BLOCKED"),
            ((2,None,14,3000,850,1600,1784,100),"UNKNOWN_INPUT"),
            ((-1,270,14,3000,850,1600,1784,100),"INVALID_INPUT")]:
            val,status=r.corrected_rr(*inputs,SAMPLE,DOC)
            self.assertIsNone(val)
            self.assertEqual(status,expected)

    def test_grid_is_matched_by_coordinate(self):
        nodes=[(42.5,2.0),(42.75,2.0)]
        a={"latitude":42.5,"longitude":2.0,"elevation":1500}
        b={"latitude":42.75,"longitude":2.0,"elevation":900}
        self.assertEqual(r.parse_nodes(json.dumps([b,a]).encode(),nodes),{nodes[0]:1500,nodes[1]:900})
        with self.assertRaises(ValueError):
            r.parse_nodes(json.dumps([a,a]).encode(),nodes)

    def test_only_ifs(self):
        self.assertEqual(r.MODEL,"ecmwf_ifs025")
        self.assertEqual(len(r.TILES),4)


if __name__=="__main__":
    unittest.main()
