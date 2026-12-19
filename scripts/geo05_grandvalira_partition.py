#!/usr/bin/env python3
"""Archived shortwave partition pilot. Preserve provider fields; no model blending."""
import argparse
import hashlib
import json
import statistics
import urllib.parse
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import alp_single_run_probe as probe
from alp_microclimate import field, finite, utc
from geo05_grandvalira_forcing import CELLS, RUNS, TIMES, PLAN_SHA256

MODELS=("ecmwf_ifs025","icon_eu","meteofrance_arome_france")
FIELDS=("shortwave_radiation","direct_radiation","diffuse_radiation","direct_normal_irradiance")
ARCHIVE_SHA="819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def axis(row):
    if not isinstance(row,dict) or row.get("error") or row.get("utc_offset_seconds")!=0:
        raise ValueError("Invalid response or timezone")
    labels=row["hourly"]["time"]
    for t in labels:
        d=datetime.fromisoformat(t.replace("Z","+00:00"))
        if d.tzinfo is not None and d.utcoffset()!=timedelta(0):
            raise ValueError("Non UTC label")
    times=[utc(t) for t in labels]
    if not times or times!=sorted(set(times)):
        raise ValueError("Invalid source axis")
    return {t:i for i,t in enumerate(times)}


def radiation(row,model,i,key):
    v=field(row,model,key,i,len(row["hourly"]["time"]),("W/m²","W/m2"))
    limit=1415 if key=="direct_normal_irradiance" else 1500
    return v if finite(v) and 0<=v<=limit else None


def classify(g,d,f,n):
    if not all(finite(v) for v in (g,d,f,n)):
        return "MISSING_OR_INVALID_FIELD"
    if min(g,d,f,n)<0 or g>1500 or d>1500 or f>1500 or n>1415:
        return "OUT_OF_RANGE"
    tolerance=max(2.,.01*g)
    if abs(g-d-f)>tolerance:
        return "CLOSURE_FAIL"
    if d>n+max(2.,.01*n):
        return "DIRECT_EXCEEDS_DNI"
    if g==0 and any(v>0 for v in (d,f,n)):
        return "NONZERO_COMPONENT_AT_ZERO_GHI"
    return "PASS"


def summarize(row,model,lat,lon,previous=None):
    idx=axis(row)
    a,b,z=(row.get(k) for k in ("latitude","longitude","elevation"))
    if not all(finite(v) for v in (a,b,z)) or abs(a-lat)>.3 or abs(b-lon)>.4:
        raise ValueError("Unexpected returned coordinates")
    old_idx=axis(previous) if previous is not None else {}
    same_grid=previous is not None and all(finite(previous.get(k)) and abs(row[k]-previous[k])<=1e-6
                                          for k in ("latitude","longitude","elevation"))
    counts=Counter()
    fields=Counter()
    residuals=[]
    fractions=[]
    for t in TIMES:
        if t not in idx:
            counts["MISSING_HOUR"]+=1
            continue
        i=idx[t]
        v=[radiation(row,model,i,k) for k in FIELDS]
        for k,x in zip(FIELDS,v):
            fields[k]+=int(x is not None)
        status=classify(*v)
        counts[status]+=1
        g,d,f,n=v
        if status=="PASS":
            residuals.append(abs(g-d-f))
            if g>0:
                counts["PASS_POSITIVE_GHI"]+=1
                fractions.append(d/g)
        if same_grid and t in old_idx:
            old=radiation(previous,model,old_idx[t],FIELDS[0])
            if old is not None and g is not None:
                counts["PAIRED_GHI"]+=1
                if abs(old-g)<=.01:
                    counts["GHI_MATCH"]+=1
                    if status=="PASS":
                        counts["MATCHED_PARTITION"]+=1
                        if g>0:
                            counts["MATCHED_POSITIVE_PARTITION"]+=1
                else:
                    counts["GHI_MISMATCH"]+=1
    return {"returned_lat":a,"returned_lon":b,"model_surface_m":z,"same_grid_as_previous":same_grid,
            "expected_hours":len(TIMES),"field_known_hours":dict(fields),
            "counts":dict(counts),"closure_max_abs_w_m2":max(residuals,default=None),
            "median_positive_hour_direct_fraction":statistics.median(fractions) if fractions else None}


def run(out,archive,get=probe.get,now=probe.now):
    out.mkdir(parents=True,exist_ok=True)
    if digest(archive.read_bytes())!=ARCHIVE_SHA:
        raise ValueError("Original forcing archive mismatch")
    with zipfile.ZipFile(archive) as az:
        if az.testzip() is not None:
            raise ValueError("Original CRC mismatch")
        original=json.loads(az.read("receipt.json"))
        if original["plan_sha256"]!=PLAN_SHA256:
            raise ValueError("Plan mismatch")
        receipt={"kind":"ARCHIVED_PARTITION_PILOT","operational":False,
                 "source_sha256":ARCHIVE_SHA,"plan_sha256":PLAN_SHA256,
                 "models":{},"expected_cell_hours_per_model":len(CELLS)*len(TIMES),
                 "cycle_attestation":"requested run, not independently provider-attested",
                 "temporal_semantics":"preceding-hour mean W/m2; no exact DNI*cos(mean solar zenith) closure",
                 "partition_origin":"provider-returned, potentially derived; not measured",
                 "longwave":None}
        stop=False
        for model in MODELS:
            result={"requested_cycle":RUNS[model]+"Z","cells":{},"status":"UNKNOWN"}
            receipt["models"][model]=result
            if original["models"][model]["requested_cycle"]!=result["requested_cycle"]:
                raise ValueError("Original requested cycle mismatch")
            if stop:
                result["status"]="NOT_REQUESTED_AFTER_429"
                continue
            for cell,(lat,lon,_) in CELLS.items():
                previous=None
                name=f"{model}-{cell.replace(':','-')}.json"
                old=original["models"][model]["cells"].get(cell,{})
                if "response_sha256" in old:
                    raw=az.read(name)
                    if digest(raw)!=old["response_sha256"]:
                        raise ValueError("Original response digest mismatch")
                    previous=json.loads(raw)
                q=urllib.parse.urlencode({"latitude":lat,"longitude":lon,"elevation":"nan",
                    "cell_selection":"nearest","models":model,"run":RUNS[model],
                    "hourly":",".join(FIELDS),"timezone":"UTC","forecast_days":3})
                try:
                    raw=get(probe.ENDPOINT+"?"+q)
                    (out/name).write_bytes(raw)
                    result["cells"][cell]={"response_sha256":digest(raw),"acquired_utc":now().isoformat(),
                                           **summarize(json.loads(raw),model,lat,lon,previous)}
                except (OSError,ValueError,TypeError,KeyError) as exc:
                    status=getattr(exc,"code",None)
                    result["cells"][cell]={"status":"UNKNOWN","error_type":type(exc).__name__,"http_status":status}
                    if status==429:
                        stop=True
                        result["status"]="RATE_LIMITED"
                        break
                    if status in (400,401,403,404,422):
                        result["status"]="MODEL_REQUEST_REJECTED"
                        break
            total=Counter()
            for c in result["cells"].values():
                total.update(c.get("counts",{}))
            result["summary"]=dict(total)
            if result["status"]=="UNKNOWN":
                result["status"]="PARTITION_CAPTURED_UNATTESTED" if total["PASS"] else "UNKNOWN_NO_VALID_PARTITION"
        (out/"receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n",encoding="utf-8")
        print(json.dumps({m:{"status":v["status"],"summary":v.get("summary"),"errors":{k:c for k,c in v["cells"].items() if "error_type" in c}}
                          for m,v in receipt["models"].items()}))
        return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir",type=Path,required=True)
    p.add_argument("--original",type=Path,required=True)
    a=p.parse_args()
    run(a.out_dir,a.original)


if __name__=="__main__":
    main()
