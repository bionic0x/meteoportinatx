"""Network-free regressions for GEO-OBS transfer and semantic eligibility."""
import io
import unittest
from scripts.geo_obs_transport import Asset, S3Asset, select_mode, s3_location, SMALL_LIMIT, BLOCK, sha
from scripts.geo_obs_semantic_validator import validate_record_semantics, validate_ledger_pair

class FakeBackend:
    def __init__(self,data): self.data=data; self.requests=[]
    def get(self,url,limit=None,token=None,interval=None):
        self.requests.append(interval)
        if interval:
            a,b=interval
            return self.data[a:b+1],len(self.data)
        return self.data,None

class Budget:
    requests=0
    transferred=0

class FakeS3:
    def __init__(self,data): self.data=data; self.last=None
    def head_object(self,**kw):
        return {"ContentLength":len(self.data),"ETag":"test-version","ResponseMetadata":{"HTTPStatusCode":200}}
    def get_object(self,**kw):
        self.last=kw
        r={"ETag":"test-version","ResponseMetadata":{"HTTPStatusCode":200}}
        data=self.data
        if "Range" in kw:
            a,b=map(int,kw["Range"][6:].split("-"))
            r["ContentRange"]=f"bytes {a}-{b}/{len(data)}"
            r["ResponseMetadata"]["HTTPStatusCode"]=206
            data=data[a:b+1]
        r["Body"]=io.BytesIO(data);r["ContentLength"]=len(data)
        return r

class TransportTests(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(select_mode(SMALL_LIMIT,True),"BOUNDED_FULL_ASSET")
        self.assertEqual(select_mode(SMALL_LIMIT+1),"HTTP_RANGE_VERIFIED")
        self.assertEqual(select_mode(SMALL_LIMIT+1,True),"S3_RANGE_VERIFIED")
        for value in (0,-1,None,True):
            with self.assertRaises(ValueError): select_mode(value)
    def test_full_hash_and_size(self):
        b=FakeBackend(b"abc")
        a=Asset(b,"unused",None,3,"odata_download")
        self.assertEqual(a.reader.read(),b"abc")
        e=a.transfer_evidence()
        self.assertEqual(e["sha256_full_asset"],sha(b"abc"))
        self.assertEqual(e["http_statuses"],[200])
        with self.assertRaises(ValueError): Asset(b,"unused",None,2,"odata_download")
    def test_range_cache_and_evidence(self):
        data=bytes(range(256))*5000
        b=FakeBackend(data); a=Asset(b,"unused",None,len(data),"odata_download")
        a.reader.seek(BLOCK-2);self.assertEqual(a.reader.read(6),data[BLOCK-2:BLOCK+4])
        a.reader.seek(BLOCK-2);a.reader.read(6)
        self.assertEqual(len(b.requests),2)
        e=a.transfer_evidence()
        self.assertEqual(e["bytes_transferred"],2*BLOCK)
        self.assertIsNone(e["sha256_full_asset"])
        self.assertTrue(e["partial_transfer"])
    def test_range_size_change(self):
        with self.assertRaises(ValueError):
            Asset(FakeBackend(b"a"*1100000),"unused",None,1100001,"odata_download")
    def test_s3_signed_range_and_version(self):
        data=b"a"*(SMALL_LIMIT+5); client=FakeS3(data);budget=Budget()
        a=Asset(S3Asset(client,"eodata","key",len(data),budget),"unused",None,len(data),"cdse_s3")
        self.assertEqual(client.last["IfMatch"],"test-version")
        self.assertEqual(client.last["Range"],"bytes=0-65535")
        self.assertEqual(a.transfer_evidence()["transport_mode"],"S3_RANGE_VERIFIED")
        self.assertEqual(budget.transferred,BLOCK)
    def test_s3_reject_200_and_wrong_content_range(self):
        class Wrong(FakeS3):
            def get_object(self,**kw):
                r=super().get_object(**kw)
                r["ResponseMetadata"]["HTTPStatusCode"]=200
                return r
        class WrongRange(FakeS3):
            def get_object(self,**kw):
                r=super().get_object(**kw);r["ContentRange"]="bytes 1-65536/999999";return r
        for cls in (Wrong,WrongRange):
            client=cls(b"x"*(SMALL_LIMIT+1));budget=Budget()
            with self.assertRaises(ValueError):
                Asset(S3Asset(client,"eodata","key",SMALL_LIMIT+1,budget),"unused",None,SMALL_LIMIT+1,"cdse_s3")
            self.assertEqual(budget.transferred,0)
    def test_s3_path(self):
        self.assertEqual(s3_location("/eodata/CLMS/product",["product","band.tif"]),("eodata","CLMS/product/band.tif"))
        for parts in (["other","band.tif"],["product",".."],["product","a/b"]):
            with self.assertRaises(ValueError): s3_location("/eodata/CLMS/product",parts)

def record(p="FSC"):
    r={"schema_version":"0.1.1","observation_class":"satellite_derived","product_type":p,"qc_flag":"PASS",
       "verification_target_utc":"2026-12-19T00:00:00Z","ingested_utc":"2026-12-19T03:00:00Z",
       "available_utc":"2026-12-19T02:00:00Z","acquisition_utc":"2026-12-18T18:00:00Z",
       "effective_observation_start_utc":"2026-12-18T18:00:00Z","effective_observation_end_utc":"2026-12-18T18:00:00Z",
       "effective_observation_utc":"2026-12-18T18:00:00Z",
       "valid_area_m2":800,"total_area_m2":1000,"valid_coverage_pct":80,"stale_area_m2":0,"unknown_age_area_m2":0,
       "license_review":"approved","sha256_source":"a"*64,"source_assets":[{"asset_id":"fixture","sha256":"a"*64}],
       "value_mean":90,"value_median":90,"measurement":"FSC_OG"}
    if p=="GFSC":
        r.update(measurement="GFSC",age_basis="pixel_AT",surface_regime="active",source_age_h=6,source_age_p90_h=6,source_age_max_h=6,at_spread_h=0,age_cutoff_h=48)
    if p in ("SWS","WDS"):
        r.update(value_mean=None,value_median=None,orbit_direction="ASC",shadow_layover_mask_applied=True,
                 sar_acquisition_utc=r["acquisition_utc"],wet_snow_area_m2=200,wet_snow_over_sector_pct=25,wet_area_fraction_pct=25)
        if p=="WDS": r.update(detected_dry_snow_area_m2=300,wet_snow_over_snowpack_pct=40)
    return r

def codes(r):
    return {x.code for x in validate_record_semantics(r)}

class SemanticTests(unittest.TestCase):
    def test_valid(self):
        for p in ("FSC","GFSC","SWS","WDS"): self.assertEqual(codes(record(p)),set())
    def test_fsc_layer(self):
        r=record();r["measurement"]="FSC"
        self.assertIn("FSC_LAYER_AMBIGUOUS",codes(r))
    def test_coverage_and_area(self):
        r=record();r.update(valid_area_m2=400,valid_coverage_pct=80,stale_area_m2=900)
        self.assertTrue({"COVERAGE_MISMATCH","EXCLUSION_AREA_OVERFLOW"}<=codes(r))
        r["valid_coverage_pct"]=40;self.assertIn("PASS_LOW_COVERAGE",codes(r))
    def test_zero_and_nan(self):
        r=record();r.update(valid_area_m2=0,valid_coverage_pct=0,value_mean=0)
        self.assertIn("METRIC_ON_EMPTY_AREA",codes(r))
        r["valid_area_m2"]=float("nan");self.assertIn("INVALID_NUMBER",codes(r))
    def test_gfsc_stale_max_not_only_p90(self):
        r=record("GFSC");r["source_age_max_h"]=49
        self.assertIn("GFSC_PASS_STALE_OR_UNKNOWN",codes(r))
    def test_gfsc_spread(self):
        r=record("GFSC")
        r.update(effective_observation_start_utc="2026-12-17T12:00:00Z",source_age_max_h=36,source_age_h=18,source_age_p90_h=32,at_spread_h=26)
        self.assertIn("GFSC_PASS_TEMPORALLY_HETEROGENEOUS",codes(r))
        r["qc_flag"]="TEMPORALLY_HETEROGENEOUS";self.assertEqual(codes(r),set())
    def test_gfsc_future(self):
        r=record("GFSC");r["effective_observation_end_utc"]="2026-12-19T01:00:00Z"
        self.assertIn("GFSC_FUTURE_PIXEL",codes(r))
    def test_sws_denominator(self):
        r=record("SWS");r.update(detected_dry_snow_area_m2=300,wet_snow_over_snowpack_pct=40)
        self.assertIn("SWS_FORBIDDEN_DRY_INFERENCE",codes(r))
    def test_wds_denominator(self):
        r=record("WDS");r["wet_snow_over_snowpack_pct"]=25
        self.assertIn("WET_PACK_MISMATCH",codes(r))
        r.update(wet_snow_area_m2=0,detected_dry_snow_area_m2=0)
        self.assertIn("WET_PACK_NO_DENOMINATOR",codes(r))
    def test_sar_mask_and_orbit(self):
        r=record("SWS");r.update(orbit_direction="UNKNOWN",shadow_layover_mask_applied=False)
        self.assertIn("SAR_PASS_WITHOUT_GEOMETRY_OR_ORBIT",codes(r))
    def test_ledger_freeze_and_late_availability(self):
        r=record()
        self.assertEqual(validate_ledger_pair(r,"2026-12-18T12:00:00Z","2026-12-18T13:00:00Z"),[])
        self.assertIn("FORECAST_NOT_FROZEN_BEFORE_OBSERVATION",{x.code for x in validate_ledger_pair(r,"2026-12-18T12:00:00Z","2026-12-18T19:00:00Z")})
    def test_ledger_rejects_synthetic_and_missing_class(self):
        for changes in ({"observation_class":"synthetic_test"},{"is_synthetic":True},{"observation_class":None},{"observation_class":"reanalysis"}):
            r=record();r.update(changes)
            self.assertIn("PAIR_OBSERVATION_CLASS_REJECTED",{x.code for x in validate_ledger_pair(r,"2026-12-18T12:00:00Z","2026-12-18T13:00:00Z")})
        r=record();del r["observation_class"]
        self.assertIn("PAIR_OBSERVATION_CLASS_REJECTED",{x.code for x in validate_ledger_pair(r,"2026-12-18T12:00:00Z","2026-12-18T13:00:00Z")})
    def test_invalid_time(self):
        r=record();r["ingested_utc"]="2026-12-19Z"
        self.assertIn("INVALID_UTC",codes(r))

if __name__=="__main__":
    unittest.main()
