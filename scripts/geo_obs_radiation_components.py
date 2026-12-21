#!/usr/bin/env python3
"""Native index inventory vs separate archived model response components."""
import argparse
import io
import json
import math
from pathlib import Path
import subprocess
import zipfile
from geo_obs_spatial_operator import canonical,sha
from geo_obs_native_dem_replay import restore_original
import tempfile

SOLAR=17311445270
SOLAR_SHA="b0b32cc484506dba0de4fad5fac9416c87be1579cf53b4318c88481f86eb453a"
COVERAGE=17311866460
FIELDS=("shortwave_radiation","direct_radiation","diffuse_radiation")


def components(g,b,d):
    if not all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=1600 for x in (g,b,d)):
        return None
    if abs(g-b-d)>max(3.,.03*g):return None
    return {"closure_error":abs(g-b-d),"beam_fraction":b/g if g>0 else None}


def audit(archive=None,originals=None):
    with tempfile.TemporaryDirectory() as tmp:
        path,r=restore_original(Path(tmp),"coverage",COVERAGE,source=originals)
        with zipfile.ZipFile(path) as z:
            indices=[]
            for name in sorted(z.namelist()):
                if not name.endswith(".index"):continue
                raw=z.read(name);rows=[json.loads(x) for x in raw.splitlines() if x.strip()]
                sfc=[x for x in rows if x.get("levtype")=="sfc"]
                if not sfc or any(x.get("date")!="20261218" or str(x.get("time")).zfill(4)!="0600" for x in sfc):
                    raise ValueError("index identity")
                params=sorted({x["param"] for x in sfc})
                indices.append({"file":name,"sha256":sha(raw),"surface_params":params,"fdir_present":"fdir" in params})
    if len(indices)!=16:raise ValueError("coverage index inventory")
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{SOLAR}/zip"],capture_output=True,check=True,timeout=60).stdout
    if len(raw)!=38937 or sha(raw)!=SOLAR_SHA:raise ValueError("separate solar ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if set(z.namelist())!={"42.5-1.5.json","42.5-2.0.json","manifest.json"} or z.testzip() is not None:
            raise ValueError("solar ZIP inventory")
        m=json.loads(z.read("manifest.json"));out=[]
        if m["cycle_utc"] is not None or m["period"]!=["2026-12-20T00:00:00+00:00","2026-12-23T00:00:00+00:00"]:
            raise ValueError("separate solar cycle/period differs")
        for key,node in m["nodes"].items():
            data=z.read(node["file"])
            if sha(data)!=node["sha256"]:raise ValueError("inner solar SHA mismatch")
            d=json.loads(data)
            if [d["latitude"],d["longitude"],d["elevation"]]!=node["location"] or d["utc_offset_seconds"]!=0:
                raise ValueError("native response identity")
            axis=d["hourly"]["time"]
            if axis!=sorted(set(axis)):raise ValueError("time axis")
            ix=[i for i,t in enumerate(axis) if "2026-12-20T00:00"<t<="2026-12-23T00:00"]
            if len(ix)!=72:raise ValueError("interval inventory")
            results=[];failed=0
            for n in range(51):
                suffix="" if n==0 else f"_member{n:02d}"
                keys=[p+suffix for p in FIELDS]
                if any(d["hourly_units"][k]!="W/m²" or len(d["hourly"][k])!=len(axis) for k in keys):
                    raise ValueError("component schema")
                for i in ix:
                    v=components(*(d["hourly"][k][i] for k in keys))
                    if v is None:failed+=1
                    else:results.append(v)
            fractions=[x["beam_fraction"] for x in results if x["beam_fraction"] is not None]
            out.append({"node":key,"source_sha256":node["sha256"],"cycle_utc":None,"valid_component_triplets":len(results),
                        "rejected_triplets":failed,"max_closure_error_w_m2":max(x["closure_error"] for x in results),
                        "positive_ghi_samples":len(fractions),"beam_fraction_range":[min(fractions),max(fractions)]})
    return {"schema":"geo-obs-radiation-component-inventory/0.1","native_index_restore":r,"ifs_indices":indices,
            "ifs_fdir_present_indices":sum(x["fdir_present"] for x in indices),"separate_solar_zip_sha256":SOLAR_SHA,
            "separate_response_period":m["period"],"separate_response_nodes":out,
            "direct_diffuse_original_ifs_replay":"UNKNOWN","cross_cycle_substitution":False,
            "operational":False,"physical_validation":False,"ledger_eligible":False,
            "limitations":["Only 16 preserved exact IFS indexes inspected; no claim about every stream or lead.",
                           "FDIR (228021) is horizontal direct accumulation; diffuse=SSRD-FDIR only on matching native support.",
                           "Separate response components close algebraically but lack proven native cycle/raw GRIB lineage. Never substitute into Dec18 replay."]}


def self_test():
    assert components(100.,40.,60.)["beam_fraction"]==.4
    assert components(100.,90.,90.) is None
    assert components(0.,0.,0.)["beam_fraction"] is None
    assert components(None,0.,0.) is None


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--archive",type=Path);p.add_argument("--originals",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.out:p.error("--out required")
    r=audit(a.archive,a.originals);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    print("FDIR",r["ifs_fdir_present_indices"],"/16 separate",r["separate_response_nodes"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
