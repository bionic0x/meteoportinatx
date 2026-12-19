"""Recover only attested same-cycle native IFS intervals from immutable archives."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile
from alp_ifs_native_decode import sha, run as decode_ifs, ARTIFACT_SHA
from alp_ifs_radiation_72h import LEADS, FIELDS, native_interval

COVERAGE_SHA = "ece8b8c409242b36885d6e70a32a300311d5994c63017e4ba447a350d03bd40b"

def receipt(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError("archive digest mismatch")
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None or len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("invalid ZIP")
        return json.loads(z.read("receipt.json"))

def combine(rows, supplement):
    """Require exact overlap before supplementing missing fields."""
    common = set(rows) & set(supplement)
    if not common or any(rows[k] != supplement[k] for k in common):
        raise ValueError("missing or inconsistent decoded overlap")
    merged = dict(rows)
    merged.update(supplement)
    valid = []
    errors = []
    for lead in LEADS:
        for field in FIELDS:
            row = merged.get((lead, field))
            if row is None:
                continue
            try:
                valid.append(native_interval(merged.get((lead-3, field)), row, lead))
            except ValueError as exc:
                errors.append({"lead":lead,"field":field,"reason":str(exc)})
    pairs = {(r["end_lead_h"],r["field"]) for r in valid}
    return {"decoded_fields":len(merged),"supplemented_fields":len(set(supplement)-set(rows)),
            "valid_field_intervals":len(pairs),"expected_field_intervals":48,
            "complete_intervals":sum(all((k,f) in pairs for f in FIELDS) for k in LEADS),
            "expected_intervals":24,"intervals":valid,"errors":errors,
            "unknown":[{"lead":k,"field":f} for k in LEADS for f in FIELDS if (k,f) not in pairs]}

def run(coverage, original, out):
    r = receipt(coverage, COVERAGE_SHA)
    old = receipt(original, ARTIFACT_SHA)
    if (r["schema"]!="alp-ifs-radiation-72h/1" or r["cycle_utc"]!="2026-12-18T06:00:00Z"
            or old["cycle_utc"]!=r["cycle_utc"]):
        raise ValueError("unexpected cycle")
    rows={}
    with zipfile.ZipFile(coverage) as z, zipfile.ZipFile(original) as o:
        for k,entry in r["leads"].items():
            if "index_sha256" in entry and sha(z.read(f"step{k}.index"))!=entry["index_sha256"]:
                raise ValueError("index digest mismatch")
            for f,field in entry["fields"].items():
                if field["status"]=="DECODED":
                    raw=z.read(f"step{k}-{f}.grib2")
                    if sha(raw)!=field["sha256"] or field["decoded"]["sha256"]!=field["sha256"]:
                        raise ValueError("field digest mismatch")
                    rows[int(k),f]=field["decoded"]
        if z.read("step9.index")!=o.read("step9.index"):
            raise ValueError("overlap index differs")
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)/"decoded.json"
        decode_ifs(original,target)
        decoded=json.loads(target.read_text())
    if decoded["errors"]:
        raise ValueError("supplement decode errors")
    supplement={(k,f):decoded["fields"][str(k)][f] for k in (9,12) for f in FIELDS}
    result=combine(rows,supplement)
    result.update(schema="alp-ifs72-frozen-recovery/1",operational=False,
                  source_archives=[COVERAGE_SHA,ARTIFACT_SHA],cycle_utc=r["cycle_utc"])
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("intervals","errors","unknown")}))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--coverage",type=Path,required=True)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.coverage,a.original,a.out)
