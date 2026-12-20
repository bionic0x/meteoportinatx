"""Bounded generative ingest tests with actual ecCodes/osmium where applicable."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import alp_xema as xema  # noqa: E402
import alp_gfs025_native_surface as grib  # noqa: E402
import geo05_pbf_offline_import as pbf  # noqa: E402
from hypothesis import given, settings, strategies as st  # noqa: E402
import eccodes as e  # noqa: E402


class IngestProperties(unittest.TestCase):
    @settings(max_examples=100,deadline=None,derandomize=True)
    @given(st.sampled_from(["V","T","I",None,"X"]),st.one_of(
        st.booleans(),st.none(),st.sampled_from(["nan","inf","-inf","bad"]),
        st.integers(min_value=-1000,max_value=1000)))
    def test_xema_invalid_value_never_validates(self,qc,value):
        raw=json.dumps([{"codi_estacio":"DP","data_lectura":"2026-12-20T12:00:00",
                         "codi_variable":"32","codi_estat":qc,"valor_lectura":value}]).encode()
        row=xema.normalize(raw)[0]
        if type(value) is int:
            self.assertEqual(row["raw_numeric_value"],float(value))
            self.assertEqual(row["validated"],qc=="V")
            self.assertEqual(row["value"],float(value) if qc in ("V","T") else None)
        else:
            self.assertIsNone(row["value"])
            self.assertFalse(row["validated"])
        self.assertEqual(row["source_timestamp"],"2026-12-20T12:00:00")

    @settings(max_examples=40,deadline=None,derandomize=True)
    @given(st.integers(min_value=0,max_value=19),st.binary(min_size=0,max_size=64))
    def test_grib_impossible_declared_lengths_fail_before_eccodes(self,length,payload):
        raw=b"GRIB"+b"\x00\x00\x00\x02"+length.to_bytes(8,"big")+payload+b"7777"
        with patch.object(e,"codes_new_from_message",side_effect=AssertionError("invalid envelope reached decoder")):
            with self.assertRaises(ValueError):
                grib.decode(raw,12)

    @settings(max_examples=30,deadline=None,derandomize=True)
    @given(st.integers(min_value=1,max_value=10000))
    def test_real_grib_truncation_cannot_pass(self,cut):
        gid=e.codes_grib_new_from_samples("regular_ll_sfc_grib2")
        try:
            raw=e.codes_get_message(gid)
        finally:
            e.codes_release(gid)
        n=1+cut%(len(raw)-1)
        with self.assertRaises(ValueError):
            grib.decode(raw[:-n],12)

    @settings(max_examples=30,deadline=None,derandomize=True)
    @given(st.binary(min_size=1,max_size=64))
    def test_pbf_hash_valid_but_invalid_header_cannot_promote(self,payload):
        # Real libosmium parse, invalid zero-length BlobHeader; hashes alone are insufficient.
        raw=b"\x00\x00\x00\x00"+payload
        ring=[(1.62,42.53),(1.72,42.53),(1.72,42.57),(1.62,42.57),(1.62,42.53)]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/pbf.NAME
            checksum=root/(pbf.NAME+".md5")
            source.write_bytes(raw)
            checksum.write_text(hashlib.md5(raw,usedforsecurity=False).hexdigest()+"  "+pbf.NAME+"\n")
            with patch.object(pbf,"boundary",return_value=ring):
                result=pbf.import_extract(source,checksum,root/"geo.json",hashlib.sha256(raw).hexdigest(),root/"out")
            self.assertNotEqual(result["status"],"CAPTURED_CANDIDATES")
            self.assertFalse(result["operational"])
            self.assertFalse(result["provider_authenticity_verified"])


if __name__=="__main__":
    unittest.main()
