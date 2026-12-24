import sys
import unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import hydro_soilgrids_wcs as w


class Tests(unittest.TestCase):
    def test_exact_envelope(self):
        p=parse_qs(urlsplit(w.url("bdod","GetCoverage","bdod_0-5cm_mean")).query)
        self.assertEqual(p["SUBSET"],["x(877000,880000)","y(4352500,4354750)"])
        self.assertEqual(p["OUTPUTCRS"],[w.CRS_URI])
        self.assertEqual(p["FORMAT"],["image/tiff"])
        self.assertEqual(p["COVERAGEID"],["bdod_0-5cm_mean"])

    def test_reject_outside_contract(self):
        for prop,cov in (("x","x_0-5cm_mean"),("bdod","clay_0-5cm_mean"),
                         ("bdod","bdod_200-289cm_mean"),("bdod","bdod_0-5cm_Q0.5")):
            with self.assertRaises(ValueError):
                w.url(prop,"GetCoverage",cov)

    def test_metadata(self):
        raw=b'<wcs:Capabilities xmlns:wcs="urn:test"><wcs:CoverageId>bdod_0-5cm_mean</wcs:CoverageId></wcs:Capabilities>'
        self.assertEqual(w.metadata_ids(raw),{"bdod_0-5cm_mean"})
        for invalid in (b"<ExceptionReport/>",b'<!DOCTYPE x [<!ENTITY z "a">]><x/>'):
            with self.assertRaises(ValueError):
                w.metadata_ids(invalid)

    def test_description_contract(self):
        raw=('<CoverageDescriptions><CoverageId>bdod_0-5cm_mean</CoverageId>'
             '<Envelope srsName="'+w.CRS_URI+'" axisLabels="x y"/>'
             '<nativeFormat>image/tiff</nativeFormat><offsetVector>250 0</offsetVector>'
             '<offsetVector>0 -250</offsetVector><uom code="W.m-2.Sr-1"/>'
             '</CoverageDescriptions>').encode()
        self.assertEqual(w.validate_description(raw,"bdod_0-5cm_mean"),["W.m-2.Sr-1"])
        with self.assertRaises(ValueError):
            w.validate_description(raw.replace(b"x y",b"lat long"),"bdod_0-5cm_mean")

    def test_no_html_as_data(self):
        try:
            import rasterio  # noqa:F401
        except ImportError:
            self.skipTest("raster dependencies only required for WCS CI")
        with self.assertRaises(ValueError):
            w.raster_summary(b"<html/>","bdod")

    def test_unmasked_density_zero_is_unknown(self):
        try:
            import numpy as np
            from rasterio.io import MemoryFile
            from rasterio.transform import from_origin
        except ImportError:
            self.skipTest("raster dependencies only required for WCS CI")
        vals=np.zeros((9,12),dtype="int16")
        vals[3,9]=125
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",height=9,width=12,count=1,dtype="int16",
                          crs=w.IGH,transform=from_origin(877000,4354750,250,250)) as ds:
                ds.write(vals,1)
            raw=mem.read()
        result=w.raster_summary(raw,"bdod")
        self.assertIsNone(result["valid_cells"])
        self.assertEqual(result["candidate_cells"],1)
        self.assertEqual(result["zero_cells"],107)
        self.assertEqual(result["mask_status"],"UNKNOWN_PROVIDER_MASK")

    def test_raster_contract(self):
        try:
            import numpy as np
            from rasterio.io import MemoryFile
            from rasterio.transform import from_origin
        except ImportError:
            self.skipTest("raster dependencies only required for WCS CI")
        w.check_bounds()
        vals=np.full((9,12),130,dtype="int16")
        vals[0,0]=-32768
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",height=9,width=12,count=1,dtype="int16",
                          crs=w.IGH,transform=from_origin(877000,4354750,250,250),nodata=-32768) as ds:
                ds.write(vals,1)
            raw=mem.read()
        result=w.raster_summary(raw,"bdod")
        self.assertEqual(result["valid_cells"],107)
        self.assertEqual(result["median"],1.3)


if __name__=="__main__":
    unittest.main()
