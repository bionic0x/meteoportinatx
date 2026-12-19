#!/usr/bin/env python3
"""Read-only replay of first prospective cloud archive and separate AROME control."""
import argparse
from datetime import timedelta
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

from geo_obs_atmosphere import MODELS, FIELDS, MAX_BYTES, utc as source_utc, parse, query
from geo_obs_atmosphere_prospective import extract_window, validate
from geo_obs_arome_cloud_control import CASES, STANDARD, HD, control_url

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=ROOT/"docs/datos/geo-obs/atmosphere-first-capture-audit-20261219.json"
PROTOCOL=ROOT/"docs/datos/geo-obs/observability-atmosphere-prospective-20261219.json"
REPO="bionic0x/meteoportinatx"


def utc(label):
    # Python 3.10 does not accept a terminal Z in fromisoformat.
    # Normalize at this new consumer boundary; preserve frozen source bytes.
    return source_utc(label[:-1]+"+00:00" if label.endswith("Z") else label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(d):
    return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError("duplicate JSON key")
        out[k]=v
    return out


def read_json(raw):
    return json.loads(raw,object_pairs_hook=unique)


def check_zip(raw,pin):
    if len(raw)!=pin["bytes"] or sha(raw)!=pin["zip_sha256"]:
        raise ValueError("original ZIP mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or len(names)>10 or any("/" in n or not n.endswith(".json") for n in names):
            raise ValueError("unexpected ZIP members")
        if any(i.file_size>MAX_BYTES for i in z.infolist()) or z.testzip() is not None:
            raise ValueError("ZIP budget or CRC")
        doc=read_json(z.read("receipt.json"))
        claim=doc.pop("sha256_receipt")
        if claim!=pin["receipt_sha256"] or sha(canonical(doc))!=claim or doc["ledger_eligible"] is not False:
            raise ValueError("receipt mismatch")
        rows=doc["rows"]
        if len(rows)!=pin["expected"]:
            raise ValueError("wrong cohort size")
        result={}
        for row in rows:
            name=row.get("raw_filename")
            if name is None:
                if row["status"]!="UNKNOWN" or "fields" in row:
                    raise ValueError("missing row promoted")
                continue
            if name=="receipt.json" or name in result:
                raise ValueError("ambiguous response")
            data=z.read(name)
            if len(data)!=row["raw_bytes"] or sha(data)!=row["raw_sha256"]:
                raise ValueError("raw response mismatch")
            result[name]=data
        if set(names)!=set(result)|{"receipt.json"} or len(result)!=pin["captured"]:
            raise ValueError("unaccounted members")
    return doc,result


def field_counts(rows,models):
    return {m:[sum(r["model"]==m and r.get("fields",{}).get(k,{}).get("status")=="VALID" for r in rows) for k in FIELDS] for m in models}


def verify_prospective(raw,pin,metadata,protocol):
    d,b=check_zip(raw,pin)
    if d["schema"]!="geo-obs-atmosphere-prospective-capture/0.1" or d["target_utc_day"]!=pin["target_day"] or d["captured"]!=pin["captured"]:
        raise ValueError("wrong prospective receipt")
    cutoff=utc(d["cutoff_utc"]); finish=utc(d["capture_finished_utc"]); created=utc(metadata["created_at"])
    run=cutoff-timedelta(hours=12)
    if d["cutoff_utc"]!=pin["cutoff_utc"] or d["capture_finished_utc"]!=pin["capture_finished_utc"] or not run<=finish<=created<cutoff:
        raise ValueError("artifact was not frozen before target day")
    if set((r["model"],r["site"]) for r in d["rows"])!={(m,s) for m in MODELS for s in protocol["sites"]}:
        raise ValueError("cohort changed")
    for row in d["rows"]:
        loc=protocol["sites"][row["site"]]
        lat,lon=loc["lat"],loc["lon"]
        if (row["requested_lat"],row["requested_lon"])!=(lat,lon) or utc(row["requested_run_utc"])!=run or row["request_url"]!=query(row["model"],lat,lon,run):
            raise ValueError("request identity mismatch")
        if not run<=utc(row["request_utc"])<=finish:
            raise ValueError("request chronology mismatch")
        if "raw_filename" in row:
            if row["status"]!="CAPTURED" or not utc(row["request_utc"])<=utc(row["acquired_utc"])<=finish:
                raise ValueError("capture chronology mismatch")
            computed=extract_window(b[row["raw_filename"]],run,cutoff,lat,lon)
            for k,v in computed.items():
                if row[k]!=v:
                    raise ValueError("forecast value differs from raw")
        elif row["model"]!="ecmwf_ifs025" or row.get("http_status")!=400:
            raise ValueError("missingness changed")
    coverage=field_counts(d["rows"],MODELS)
    if coverage!=pin["field_coverage"]:
        raise ValueError("field coverage changed")
    return {"status":"ORIGINAL_PARTIAL_CAPTURE_VERIFIED","capture_before_cutoff":True,
            "artifact_created_utc":metadata["created_at"],"expected":9,"captured":6,
            "field_coverage":coverage,"complete_fixed_total_ensemble_sites":0,
            "complete_fixed_high_ensemble_sites":0,"independent_outcome_count":0}


def verify_control(raw,pin,metadata):
    d,b=check_zip(raw,pin)
    if d["schema"]!="geo-obs-arome-cloud-control/0.1" or d["model"]!=STANDARD or d["comparison_model"]!=HD:
        raise ValueError("wrong control")
    for row,case in zip(d["rows"],CASES):
        site,day,lat,lon,run,target,fsc=case
        if (row["site"],row["date"],row["requested_lat"],row["requested_lon"],row["requested_run_utc"],row["target_utc"],row["fsc_id"])!=case:
            raise ValueError("control cohort changed")
        if row["model"]!=STANDARD or row["request_url"]!=control_url(lat,lon,utc(run)):
            raise ValueError("control request changed")
        if "raw_filename" in row:
            if not utc(row["request_utc"])<=utc(row["acquired_utc"])<=utc(metadata["created_at"]):
                raise ValueError("control chronology")
            parsed=parse(b[row["raw_filename"]],utc(run),utc(target),lat,lon)
            for k,v in parsed.items():
                if row[k]!=v:
                    raise ValueError("control value differs from raw")
        elif row["error_type"]!="URLError" or site!="masella" or day!="2026-12-10":
            raise ValueError("control missingness changed")
    coverage=field_counts(d["rows"],(STANDARD,))
    if coverage!=pin["field_coverage"]:
        raise ValueError("control field coverage")
    return {"status":"RETROSPECTIVE_CONTROL_VERIFIED_NOT_FALLBACK","expected":3,"captured":2,"field_coverage":coverage}


def artifact(pin):
    path=f"repos/{REPO}/actions/artifacts/{pin['artifact']}"
    def get(url):
        return subprocess.run(["gh","api",url],capture_output=True,check=True,timeout=30).stdout
    meta=read_json(get(path))
    if (meta["id"]!=pin["artifact"] or meta["size_in_bytes"]!=pin["bytes"] or meta["digest"]!="sha256:"+pin["zip_sha256"] or
        meta["created_at"]!=pin["artifact_created_utc"] or meta["workflow_run"]["id"]!=50520983527):
        raise ValueError("independent artifact metadata mismatch")
    return get(path+"/zip"),meta


def audit():
    m=read_json(MANIFEST.read_bytes())
    protocol=validate(PROTOCOL.read_bytes())
    p,pm=artifact(m["prospective"]);c,cm=artifact(m["control"])
    return {"schema":"geo-obs-first-capture-replay/0.1","ledger_eligible":False,
            "physical_validation":False,"prospective":verify_prospective(p,m["prospective"],pm,protocol),
            "control":verify_control(c,m["control"],cm),"source_run":m["source_run"],
            "scope":"No replacement, no skill, no imputation, no independent provider cycle attestation."}


def self_test():
    m=read_json(MANIFEST.read_bytes())
    assert m["prospective"]["expected"]==9 and m["prospective"]["captured"]==6
    assert utc(m["prospective"]["artifact_created_utc"])<utc(m["prospective"]["cutoff_utc"])
    assert m["prospective"]["field_coverage"]["meteofrance_arome_france_hd"][0]==0
    assert m["control"]["field_coverage"][STANDARD]==[2,2,2,2]
    validate(PROTOCOL.read_bytes())
    try:
        check_zip(b"tamper",m["prospective"])
    except ValueError:
        pass
    else:
        raise AssertionError("altered archive accepted")
    print("Frozen first-capture contract and archive tamper checks PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.out:
        p.error("--out required")
    report=audit()
    report["sha256_receipt"]=sha(canonical(report))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(report,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
