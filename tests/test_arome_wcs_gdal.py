import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import arome_wcs_gdal as g


class Header(unittest.TestCase):
    def test_signed(self):
        self.assertEqual(g.signed(bytes.fromhex("800c")),-12)
        self.assertEqual(g.signed(bytes.fromhex("000c")),12)
    def test_wrong_magic_and_length(self):
        with self.assertRaises(ValueError):
            g.sections(b"not GRIB")
        with self.assertRaises(ValueError):
            g.sections(b"GRIB"+b"\\x00"*16)
    def test_unknown_roster(self):
        with self.assertRaises(ValueError):
            g.header(b"","001","terrain",None,0,"2026-12-20T12:00:00Z",(1,42,2,43))
    def test_noninstant_unsupported(self):
        with self.assertRaises(ValueError):
            g.header(b"","001","wind",2,0,"2026-12-20T12:00:00Z",(1,42,2,43))


if __name__=="__main__":
    unittest.main()
