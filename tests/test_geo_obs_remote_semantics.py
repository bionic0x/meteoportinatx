"""Offline v0.2 remote diagnostic regressions; fixtures never leave memory."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from scripts.geo_obs_semantic_validator import validate_record_semantics, validate_ledger_pair

try:
    from jsonschema import Draft202012Validator, FormatChecker
except ImportError:
    Draft202012Validator = None

def fixture():
    # Entirely synthetic fixture representing the shape of an actual record; never emitted.
    return dict(schema_version="0.2.0", observation_class="satellite_derived",
        is_synthetic=False, ledger_eligible=False, source_id="cdse_openeo",
        product_type="S2_L2A", measurement="NDSI", units="1",
        source_collection_id="SENTINEL2_L2A", source_version=None,
        source_product_ids=[], geometry_id="fixture", geometry_sha256="a"*64,
        native_resolution_m=20, working_resolution_m=20,
        native_support_description="fixture SWIR support",
        product_nominal_date="2026-12-17",
        effective_observation_start_utc="2026-12-17T10:00:00Z",
        effective_observation_end_utc="2026-12-17T10:00:00Z",
        available_utc=None, ingested_utc="2026-12-19T00:00:00Z",
        verification_target_utc="2026-12-17T10:00:00Z",
        total_area_m2=1000, valid_area_m2=600, valid_coverage_pct=60,
        value_mean=-0.2, value_median=0.1, value_uncertainty=None,
        uncertainty_method=None, qa_method="fixture only", qa_audited=False,
        qc_flag="UNKNOWN", sha256_source=None, source_assets=[],
        license_id="unreviewed", license_review="pending",
        backend_endpoint="https://openeo.dataspace.copernicus.eu/openeo/1.2",
        backend_version=None, remote_job_id="fixture", process_graph_sha256="b"*64,
        output_sha256="c"*64, processing_method="fixture only", reported_credits=None)

def lst():
    r=fixture()
    r.update(product_type="S3_SLSTR_L2_LST", measurement="LST", units="K",
        source_collection_id="SENTINEL3_SLSTR_L2_LST", native_resolution_m=1000,
        working_resolution_m=1000, value_mean=270, value_median=269)
    return r

def codes(r):
    return {v.code for v in validate_record_semantics(r)}

class RemoteSemanticTests(unittest.TestCase):
    def test_signed_ndsi_and_lst(self):
        for r in (fixture(),lst()):
            self.assertEqual(codes(r),set())

    def test_ranges_and_units(self):
        r=fixture(); r["value_mean"]=-1.1
        self.assertIn("REMOTE_VALUE_RANGE",codes(r))
        r=fixture(); r["measurement"]="ALBEDO_BROADBAND_ESTIMATED"
        self.assertIn("REMOTE_VALUE_RANGE",codes(r))
        r=lst(); r["units"]="C"
        self.assertIn("REMOTE_PRODUCT_UNIT_MISMATCH",codes(r))
        r=lst(); r["value_mean"]=0
        self.assertIn("REMOTE_VALUE_RANGE",codes(r))

    def test_empty_and_coverage(self):
        r=fixture(); r.update(valid_area_m2=0,valid_coverage_pct=0)
        self.assertIn("METRIC_ON_EMPTY_AREA",codes(r))
        r.update(value_mean=None,value_median=None)
        self.assertEqual(codes(r),set())
        r=fixture(); r["valid_coverage_pct"]=61
        self.assertIn("COVERAGE_MISMATCH",codes(r))
        r=fixture(); r["qc_flag"]="LOW_COVERAGE"
        self.assertIn("REMOTE_LOW_COVERAGE_FLAG_MISMATCH",codes(r))

    def test_temporal_and_resolution(self):
        r=fixture(); r["effective_observation_start_utc"]=None
        self.assertIn("INVALID_UTC",codes(r))
        r=fixture(); r["available_utc"]="2026-12-16T00:00:00Z"
        self.assertIn("OBS_AFTER_AVAILABILITY",codes(r))
        r=lst(); r["working_resolution_m"]=20
        self.assertIn("REMOTE_LST_FALSE_RESOLUTION",codes(r))

    def test_output_hash_not_source(self):
        r=fixture(); r["sha256_source"]=r["output_sha256"]
        self.assertIn("REMOTE_SOURCE_HASH_UNSUPPORTED",codes(r))
        r["source_assets"]=[{"asset_id":"fixture","sha256":"d"*64}]
        self.assertIn("REMOTE_SOURCE_HASH_MISMATCH",codes(r))
        r["sha256_source"]="d"*64
        self.assertEqual(codes(r),set())
        r["source_assets"].append({"asset_id":"fixture","sha256":"d"*64})
        self.assertIn("REMOTE_SOURCE_ASSET_DUPLICATE",codes(r))

    def test_ledger_fail_closed(self):
        r=fixture()
        findings=validate_ledger_pair(r,"2026-12-16T00:00:00Z","2026-12-16T01:00:00Z")
        self.assertIn("PAIR_REMOTE_DIAGNOSTIC_REJECTED",{v.code for v in findings})
        r.update(ledger_eligible=True,qc_flag="PASS")
        self.assertIn("REMOTE_DIAGNOSTIC_ONLY",codes(r))
        r=fixture(); r["is_synthetic"]=True
        self.assertIn("REMOTE_DIAGNOSTIC_ONLY",codes(r))

@unittest.skipIf(Draft202012Validator is None,"jsonschema is required in dedicated P2 CI")
class RemoteSchemaTests(unittest.TestCase):
    def test_structural_and_product_specific(self):
        p=Path(__file__).resolve().parents[1]/"schemas"/"geo_obs_record_v0.2.schema.json"
        s=json.loads(p.read_text()); Draft202012Validator.check_schema(s)
        v=Draft202012Validator(s,format_checker=FormatChecker())
        for r in (fixture(),lst()):
            self.assertTrue(v.is_valid(r),list(v.iter_errors(r)))
        for key,value in (("units","K"),("value_mean",-2),("ledger_eligible",True),
                          ("qa_audited",True),("qc_flag","PASS"),("output_sha256","x")):
            r=fixture(); r[key]=value
            self.assertFalse(v.is_valid(r),key)
        r=fixture(); del r["remote_job_id"]
        self.assertFalse(v.is_valid(r))
        r=fixture(); r.update(valid_area_m2=0,valid_coverage_pct=0)
        self.assertFalse(v.is_valid(r))

if __name__=="__main__":
    unittest.main()
