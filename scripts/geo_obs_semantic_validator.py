"""Semantic checks for the flat GEO-OBS 0.1.1 observation schema."""
import argparse
from dataclasses import dataclass
import datetime as dt
import json
import hashlib
import math
from pathlib import Path

@dataclass(frozen=True)
class Violation:
    code: str
    message: str

def validate_remote_diagnostic(r):
    """v0.2.0 optical/thermal records: diagnostic only; pair gate always rejects."""
    violations=[]
    def fail(code,detail=""):
        violations.append(Violation(code,detail or code))
    def numeric(key,required=False):
        x=r.get(key)
        if x is None and not required:
            return None
        if type(x) not in (int,float) or not math.isfinite(x):
            fail("INVALID_NUMBER",key)
            return None
        return x
    def utc(key,required=False):
        x=r.get(key)
        if x is None and not required:
            return None
        try:
            if not isinstance(x,str) or not x.endswith("Z") or "T" not in x:
                raise ValueError()
            return dt.datetime.fromisoformat(x[:-1]+"+00:00")
        except (ValueError,TypeError):
            fail("INVALID_UTC",key)
            return None
    def is_sha(x):
        return isinstance(x,str) and len(x)==64 and all(y in "0123456789abcdef" for y in x)
    if (r.get("schema_version")!="0.2.0" or r.get("observation_class")!="satellite_derived"
        or r.get("is_synthetic") is not False or r.get("ledger_eligible") is not False
        or r.get("qa_audited") is not False or r.get("qc_flag") not in ("UNKNOWN","LOW_COVERAGE","REJECT")):
        fail("REMOTE_DIAGNOSTIC_ONLY")
    if r.get("source_id")!="cdse_openeo" or r.get("backend_endpoint")!="https://openeo.dataspace.copernicus.eu/openeo/1.2":
        fail("REMOTE_BACKEND_IDENTITY")
    m=r.get("measurement")
    expected={"NDSI":("S2_L2A","SENTINEL2_L2A","1",-1,1),
              "ALBEDO_BROADBAND_ESTIMATED":("S2_L2A","SENTINEL2_L2A","1",0,1),
              "LST":("S3_SLSTR_L2_LST","SENTINEL3_SLSTR_L2_LST","K",0,None)}
    e=expected.get(m) if isinstance(m,str) else None
    if not e or (r.get("product_type"),r.get("source_collection_id"),r.get("units"))!=e[:3]:
        fail("REMOTE_PRODUCT_UNIT_MISMATCH")
    total=numeric("total_area_m2",True); valid=numeric("valid_area_m2",True)
    coverage=numeric("valid_coverage_pct",True)
    if total is None or total<=0 or valid is None or valid<0 or valid>total:
        fail("REMOTE_AREA_INVALID")
    elif coverage is None or not 0<=coverage<=100 or not math.isclose(coverage,100*valid/total,abs_tol=.01,rel_tol=0):
        fail("COVERAGE_MISMATCH")
    if r.get("qc_flag")=="LOW_COVERAGE" and coverage is not None and coverage>=50:
        fail("REMOTE_LOW_COVERAGE_FLAG_MISMATCH")
    for key in ("value_mean","value_median","value_uncertainty"):
        x=numeric(key)
        if x is not None and (valid is None or valid<=0):
            fail("METRIC_ON_EMPTY_AREA",key)
        if x is None:
            continue
        if key=="value_uncertainty":
            if x<0 or not r.get("uncertainty_method"): fail("REMOTE_UNCERTAINTY_INVALID")
        elif e and (x<e[3] or (e[4] is not None and x>e[4]) or (m=="LST" and x==0)):
            fail("REMOTE_VALUE_RANGE",key)
    if valid and valid>0 and any(r.get(k) is None for k in ("value_mean","value_median")):
        fail("REMOTE_MISSING_METRIC")
    if r.get("value_uncertainty") is None and r.get("uncertainty_method") is not None:
        fail("REMOTE_UNCERTAINTY_WITHOUT_VALUE")
    native=numeric("native_resolution_m",True); working=numeric("working_resolution_m",True)
    if native is None or working is None or native<=0 or working<=0:
        fail("REMOTE_RESOLUTION_INVALID")
    elif m=="LST" and working<native:
        fail("REMOTE_LST_FALSE_RESOLUTION")
    start=utc("effective_observation_start_utc",bool(valid and valid>0))
    end=utc("effective_observation_end_utc",bool(valid and valid>0))
    available=utc("available_utc")
    ingested=utc("ingested_utc",True)
    utc("verification_target_utc",True)
    if (start is None)!=(end is None): fail("REMOTE_INCOMPLETE_INTERVAL")
    if start and end and start>end: fail("TIME_REVERSED_INTERVAL")
    for x in (start,end,available):
        if x and ingested and x>ingested: fail("OBS_AFTER_INGEST")
    if end and available and end>available: fail("OBS_AFTER_AVAILABILITY")
    for key in ("geometry_sha256","process_graph_sha256","output_sha256"):
        if not is_sha(r.get(key)): fail("REMOTE_HASH_INVALID",key)
    for key in ("geometry_id","native_support_description","qa_method","remote_job_id","processing_method","license_id"):
        if not isinstance(r.get(key),str) or not r[key].strip(): fail("REMOTE_PROVENANCE_MISSING",key)
    credits=numeric("reported_credits")
    if credits is not None and credits<0: fail("REMOTE_CREDITS_INVALID")
    assets=r.get("source_assets")
    source_hash=r.get("sha256_source")
    if not isinstance(assets,list):
        fail("REMOTE_SOURCE_ASSETS_INVALID")
    else:
        ids=set(); complete=True
        for a in assets:
            if not isinstance(a,dict) or not isinstance(a.get("asset_id"),str) or not a["asset_id"]:
                fail("REMOTE_SOURCE_ASSET_INVALID"); complete=False; continue
            if a["asset_id"] in ids: fail("REMOTE_SOURCE_ASSET_DUPLICATE"); complete=False
            ids.add(a["asset_id"])
            h=a.get("sha256")
            if h is None: complete=False
            elif not is_sha(h): fail("REMOTE_SOURCE_ASSET_HASH_INVALID"); complete=False
        if source_hash is not None:
            if not is_sha(source_hash) or not assets or not complete:
                fail("REMOTE_SOURCE_HASH_UNSUPPORTED")
            else:
                manifest=sorted(assets,key=lambda a:a["asset_id"])
                expected_hash=(manifest[0]["sha256"] if len(manifest)==1 else
                    hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")).hexdigest())
                if expected_hash!=source_hash: fail("REMOTE_SOURCE_HASH_MISMATCH")
    return violations


def validate_record_semantics(r):
    if not isinstance(r,dict):
        return [Violation("INVALID_RECORD","expected object")]
    if r.get("schema_version")=="0.2.0":
        return validate_remote_diagnostic(r)
    v=[]
    def fail(code,detail=""):
        v.append(Violation(code,detail or code))
    def number(key,required=False):
        x=r.get(key)
        if x is None and not required:
            return None
        if type(x) not in (int,float) or not math.isfinite(x) or x<0:
            fail("INVALID_NUMBER",key)
            return None
        return x
    def time(key,required=False):
        x=r.get(key)
        if x is None and not required:
            return None
        try:
            if not isinstance(x,str) or not x.endswith("Z"):
                raise ValueError()
            parsed=dt.datetime.fromisoformat(x[:-1]+"+00:00")
            if parsed.tzinfo is None or parsed.utcoffset()!=dt.timedelta(0):
                raise ValueError()
            return parsed
        except (ValueError,TypeError):
            fail("INVALID_UTC",key)
            return None
    def match(a,b,code,tolerance=.01):
        if a is not None and b is not None and not math.isclose(a,b,rel_tol=0,abs_tol=tolerance):
            fail(code)
    p=r.get("product_type"); passed=r.get("qc_flag")=="PASS"
    if r.get("schema_version")!="0.1.1" or p not in ("FSC","GFSC","SWS","WDS"):
        fail("WRONG_CONTRACT")
    # Optional times remain unknown on rejected records, never fabricated.
    target=time("verification_target_utc",True); ing=time("ingested_utc",True)
    start=time("effective_observation_start_utc",passed)
    end=time("effective_observation_end_utc",passed)
    eff=time("effective_observation_utc",passed and p=="GFSC")
    acq=time("acquisition_utc")
    avail=time("available_utc")
    sar=time("sar_acquisition_utc",passed and p in ("SWS","WDS"))
    optical=time("optical_acquisition_utc")
    if start and end and start>end: fail("TIME_REVERSED_INTERVAL")
    if eff and ((start and eff<start) or (end and eff>end)): fail("EFFECTIVE_OUTSIDE_INTERVAL")
    if p=="GFSC" and eff and end and eff!=end: fail("GFSC_EFFECTIVE_NOT_LATEST")
    for t in (start,end,eff,acq,sar,optical):
        if t and ing and t>ing: fail("OBS_AFTER_INGEST")
        if t and avail and t>avail: fail("OBS_AFTER_AVAILABILITY")
    if avail and ing and avail>ing: fail("AVAILABLE_AFTER_INGEST")
    if p=="GFSC" and target and end and end>target: fail("GFSC_FUTURE_PIXEL")
    total=number("total_area_m2",True); valid=number("valid_area_m2",True)
    stale=number("stale_area_m2",True); unknown=number("unknown_age_area_m2",True)
    pct=number("valid_coverage_pct",True)
    if total==0: fail("ZERO_TOTAL_AREA")
    if total is not None and valid is not None:
        if valid>total+1e-6: fail("VALID_EXCEEDS_TOTAL")
        if stale is not None and unknown is not None and valid+stale+unknown>total+1e-6: fail("EXCLUSION_AREA_OVERFLOW")
        if total>0: match(pct,100*valid/total,"COVERAGE_MISMATCH")
    fields=("value_mean","value_median","wet_area_fraction_pct","wet_snow_over_sector_pct","wet_snow_over_snowpack_pct")
    for key in fields:
        x=number(key)
        if x is not None and x>100: fail("PERCENT_OUT_OF_RANGE",key)
        if valid==0 and r.get(key) is not None: fail("METRIC_ON_EMPTY_AREA",key)
    if passed and (pct is None or pct<50): fail("PASS_LOW_COVERAGE")
    wet=number("wet_snow_area_m2"); dry=number("detected_dry_snow_area_m2")
    wet_sector=number("wet_snow_over_sector_pct"); wet_pack=number("wet_snow_over_snowpack_pct")
    if valid is not None and wet is not None:
        if wet>valid+1e-6: fail("WET_AREA_OVERFLOW")
        if dry is not None and wet+dry>valid+1e-6: fail("SNOW_AREA_OVERFLOW")
        if valid>0: match(wet_sector,100*wet/valid,"WET_SECTOR_MISMATCH")
    if dry is not None and valid is not None and dry>valid+1e-6: fail("DRY_AREA_OVERFLOW")
    if wet_sector is not None and (wet is None or not valid): fail("WET_SECTOR_NO_DENOMINATOR")
    alias=number("wet_area_fraction_pct")
    if (alias is None)!=(wet_sector is None): fail("WET_ALIAS_MISSING")
    match(alias,wet_sector,"WET_ALIAS_MISMATCH")
    if p=="SWS" and (r.get("wet_snow_over_snowpack_pct") is not None or r.get("detected_dry_snow_area_m2") is not None):
        fail("SWS_FORBIDDEN_DRY_INFERENCE")
    if wet_pack is not None:
        if p!="WDS" or wet is None or dry is None or wet+dry<=0:
            fail("WET_PACK_NO_DENOMINATOR")
        else: match(wet_pack,100*wet/(wet+dry),"WET_PACK_MISMATCH")
    if p in ("SWS","WDS"):
        if r.get("value_mean") is not None or r.get("value_median") is not None: fail("CATEGORICAL_MEAN")
        if passed and (r.get("orbit_direction") not in ("ASC","DESC") or r.get("shadow_layover_mask_applied") is not True):
            fail("SAR_PASS_WITHOUT_GEOMETRY_OR_ORBIT")
        if passed and (wet_sector is None or wet is None): fail("SAR_PASS_WITHOUT_WET_AREA")
    elif any(r.get(k) is not None for k in ("wet_snow_area_m2","detected_dry_snow_area_m2","wet_snow_over_sector_pct","wet_snow_over_snowpack_pct","wet_area_fraction_pct")):
        fail("OPTICAL_SAR_METRIC_MIX")
    if p=="GFSC":
        mean=number("source_age_h",passed); q90=number("source_age_p90_h",passed)
        maximum=number("source_age_max_h",passed); spread=number("at_spread_h",passed)
        cutoff=number("age_cutoff_h",passed)
        if maximum is not None and any(x is not None and x>maximum+1e-6 for x in (mean,q90,spread)):
            fail("GFSC_AGE_ORDER")
        if passed and (r.get("age_basis")!="pixel_AT" or cutoff is None or cutoff<=0 or cutoff>48 or maximum is None or maximum>cutoff+1e-6):
            fail("GFSC_PASS_STALE_OR_UNKNOWN")
        if target and start and end and maximum is not None:
            match(maximum,(target-start).total_seconds()/3600,"GFSC_MAX_AGE_TIME_MISMATCH",.001)
            minimum=(target-end).total_seconds()/3600
            if any(x is not None and x<minimum-1e-6 for x in (mean,q90)):
                fail("GFSC_AGE_BELOW_MIN")
            if spread is not None and spread>(end-start).total_seconds()/3600+1e-6:
                fail("GFSC_SPREAD_EXCEEDS_INTERVAL")
        if spread is not None and spread>24 and r.get("surface_regime") in ("active","unknown") and passed:
            fail("GFSC_PASS_TEMPORALLY_HETEROGENEOUS")
    if passed and p in ("FSC","GFSC") and any(r.get(k) is None for k in ("value_mean","value_median")): fail("PASS_WITHOUT_FSC_METRIC")
    if p=="FSC" and r.get("measurement") not in ("FSC_OG","FSC_TOC"): fail("FSC_LAYER_AMBIGUOUS")
    if passed and (r.get("license_review")!="approved" or not r.get("sha256_source") or not r.get("source_assets")):
        fail("PASS_WITHOUT_PROVENANCE")
    return v

def validate_ledger_pair(record, forecast_issued_utc, forecast_frozen_utc):
    """Retrospective verification can use observations published after the forecast."""
    v=validate_record_semantics(record)
    if not isinstance(record,dict):
        return v
    if record.get("schema_version")=="0.2.0":
        v.append(Violation("PAIR_REMOTE_DIAGNOSTIC_REJECTED","v0.2.0 diagnostics cannot enter ledger"))
    if record.get("observation_class")!="satellite_derived" or record.get("is_synthetic",False) is not False:
        v.append(Violation("PAIR_OBSERVATION_CLASS_REJECTED","only real satellite-derived observations are eligible; synthetic, missing or unknown class forbidden"))
    def parse(s):
        if not isinstance(s,str) or not s.endswith("Z"):
            raise ValueError()
        parsed=dt.datetime.fromisoformat(s[:-1]+"+00:00")
        if parsed.tzinfo is None or parsed.utcoffset()!=dt.timedelta(0):
            raise ValueError()
        return parsed
    try:
        issued,frozen,start,target=map(parse,(forecast_issued_utc,forecast_frozen_utc,record.get("effective_observation_start_utc"),record.get("verification_target_utc")))
        if not issued<=frozen<min(start,target):
            v.append(Violation("FORECAST_NOT_FROZEN_BEFORE_OBSERVATION","forecast freeze must predate observation and target"))
    except (TypeError,ValueError):
        v.append(Violation("PAIR_TIME_UNKNOWN","forecast or observation time missing"))
    if record.get("qc_flag")!="PASS":
        v.append(Violation("PAIR_QC_NOT_PASS","record not eligible"))
    return v

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files",nargs="+",type=Path)
    args=parser.parse_args()
    errors=0
    count=0
    for path in args.files:
        raw=path.read_text()
        records=[json.loads(line) for line in raw.splitlines() if line.strip()] if path.suffix==".jsonl" else json.loads(raw)
        if isinstance(records,dict): records=[records]
        if not isinstance(records,list) or not records: raise ValueError("empty or invalid record set")
        for i,r in enumerate(records):
            count+=1
            findings=validate_record_semantics(r)
            errors+=len(findings)
            for x in findings: print(f"{path.name}:{i} {x.code} {x.message}")
    print(f"records={count} violations={errors}")
    return int(bool(errors))

if __name__=="__main__":
    raise SystemExit(main())
