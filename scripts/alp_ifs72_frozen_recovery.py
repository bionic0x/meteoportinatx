"""Recover only attested same-cycle native IFS intervals from immutable archives."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile
from alp_ifs_native_decode import sha, decode, run as decode_ifs, ARTIFACT_SHA
from alp_ifs_radiation_72h import LEADS, FIELDS, native_interval

COVERAGE_SHA = "ece8b8c409242b36885d6e70a32a300311d5994c63017e4ba447a350d03bd40b"

SELECTIVE_SHA = "1ed7770d43c9cc973c622d67da3a65d05f9eacfaf8f267c81fefc00a0593b95f"
ANCHOR_SHA = "f9ab43628034cee2c091ce66e9e1eb67e1a843bd1ed96f41079e8d5a4ce02863"


def add_verified_fields(rows, extra):
    """No overwriting immutable evidence."""
    if set(rows) & set(extra):
        raise ValueError("selective supplement repeats an existing field")
    return {**rows, **extra}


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

def run(coverage, original, out, selective=None):
    r = receipt(coverage, COVERAGE_SHA)
    old = receipt(original, ARTIFACT_SHA)
    if (r["schema"]!="alp-ifs-radiation-72h/1" or r["cycle_utc"]!="2026-12-18T06:00:00Z"
            or old["cycle_utc"]!=r["cycle_utc"]):
        raise ValueError("unexpected cycle")
    rows={}
    indexes={}
    with zipfile.ZipFile(coverage) as z, zipfile.ZipFile(original) as o:
        for k,entry in r["leads"].items():
            if "index_sha256" in entry:
                idx = z.read(f"step{k}.index")
                if sha(idx)!=entry["index_sha256"]:
                    raise ValueError("index digest mismatch")
                indexes[k] = idx
            for f,field in entry["fields"].items():
                if field["status"]=="DECODED":
                    raw=z.read(f"step{k}-{f}.grib2")
                    if sha(raw)!=field["sha256"] or field["decoded"]["sha256"]!=field["sha256"]:
                        raise ValueError("field digest mismatch")
                    row = decode(raw, f, int(k))
                    if row != field["decoded"]:
                        raise ValueError("fresh decode differs from frozen receipt")
                    rows[int(k),f]=row
        if z.read("step9.index")!=o.read("step9.index"):
            raise ValueError("overlap index differs")
        for k in ("9","12"):
            idx = o.read(f"step{k}.index")
            if sha(idx)!=old["fields"][k]["index_sha256"] or (k in indexes and idx!=indexes[k]):
                raise ValueError("original index mismatch")
            indexes[k]=idx
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)/"decoded.json"
        decode_ifs(original,target)
        decoded=json.loads(target.read_text())
    if decoded["errors"]:
        raise ValueError("supplement decode errors")
    supplement={(k,f):decoded["fields"][str(k)][f] for k in (9,12) for f in FIELDS}
    result=combine(rows,supplement)
    archives=[COVERAGE_SHA,ARTIFACT_SHA]
    if selective is not None:
        s=receipt(selective,SELECTIVE_SHA)
        if s["schema"]!="alp-ifs72-selective-recovery/1" or s["cycle_utc"]!=r["cycle_utc"] or s["selected_source"]!="ecmwf":
            raise ValueError("unexpected selective archive")
        extra={}
        with zipfile.ZipFile(selective) as z:
            anchor=z.read("ecmwf-anchor.index")
            if anchor!=indexes["9"] or sha(z.read("ecmwf-anchor.grib2"))!=ANCHOR_SHA:
                raise ValueError("selective anchor differs")
            for k,entry in s["leads"].items():
                idx=z.read(f"step{k}.index")
                if sha(idx)!=entry["index_sha256"] or (k in indexes and idx!=indexes[k]):
                    raise ValueError("selective index mismatch")
                indexes[k]=idx
                for f,field in entry["fields"].items():
                    if field["status"]!="DECODED":
                        raise ValueError("selective field missing")
                    raw=z.read(f"step{k}-{f}.grib2")
                    if len(raw)!=field["bytes"] or sha(raw)!=field["sha256"]:
                        raise ValueError("selective member mismatch")
                    row=decode(raw,f,int(k))
                    if row!=field["decoded"]:
                        raise ValueError("selective decode mismatch")
                    extra[int(k),f]=row
        base={**rows,**supplement}
        merged=add_verified_fields(base,extra)
        # Exact overlap with the original supplement remains mandatory.
        result=combine(merged,supplement)
        result["supplemented_fields"]=len(set(supplement)-set(rows))+len(extra)
        result["selective_fields"]=len(extra)
        if set(merged)!={(k,f) for k in LEADS for f in FIELDS} or len(indexes)!=len(LEADS):
            raise ValueError("incomplete reconstructed inventory")
        if result["valid_field_intervals"]!=48 or result["complete_intervals"]!=24:
            raise ValueError("incomplete reconstructed intervals")
        archives.append(SELECTIVE_SHA)
    result.update(schema="alp-ifs72-frozen-recovery/1",operational=False,
                  source_archives=archives,cycle_utc=r["cycle_utc"])
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("intervals","errors","unknown")}))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--coverage",type=Path,required=True)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--selective",type=Path)
    a=p.parse_args()
    run(a.coverage,a.original,a.out,a.selective)
