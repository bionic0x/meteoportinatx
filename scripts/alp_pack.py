#!/usr/bin/env python3
"""RC4-D: explicit hourly snow water equivalent mass-balance scenarios."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

DDF={"low_melt":2.0,"central":3.5,"high_melt":5.0}


def nonnegative(x):
    return type(x) in (float,int) and math.isfinite(x) and x>=0


def step(natural,technical,snow,produced,t,ddf):
    if not all(nonnegative(x) for x in (natural,technical,snow,produced,ddf)) or type(t) not in (int,float) or not math.isfinite(t):
        return None
    n,a=natural+snow,technical+produced
    total=n+a
    melt=min(total,ddf*max(0,t)/24)
    fraction=(total-melt)/total if total else 0
    return n*fraction,a*fraction,melt


def simulate(spec):
    """Inputs in mm SWE. No conversion of snow depth to mass without density."""
    if spec.get("schema")!="alp-pack-input/1" or spec.get("basis") not in ("hypothesis","caller_supplied_swe"):
        raise ValueError("explicit initial SWE basis required")
    times=[datetime.fromisoformat(x.replace("Z","+00:00")) for x in spec["times_utc"]]
    if not times or len(times)>240 or any(x.utcoffset()!=timedelta(0) for x in times) or any(b-a!=timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("hourly UTC forcing required")
    keys=("natural_swe_input_mm","technical_swe_input_mm","temperature_c")
    if any(len(spec[k])!=len(times) for k in keys):
        raise ValueError("forcing length mismatch")
    initial=spec["initial"]
    n,a=initial.get("natural_swe_mm"),initial.get("technical_swe_mm")
    for x in (n,a):
        if x is not None and not nonnegative(x):
            raise ValueError("negative or invalid initial mass")
    rho=spec.get("assumed_density_kg_m3")
    if rho is not None and (not nonnegative(rho) or not 50<=rho<=900):
        raise ValueError("invalid explicit density")
    out={}
    for name,ddf in DDF.items():
        natural,technical=n,a
        rows=[]
        for i,t in enumerate(times):
            snow,produced,temp=(spec[k][i] for k in keys)
            r=step(natural,technical,snow,produced,temp,ddf)
            if r is None:
                natural=technical=None
                rows.append({"interval_start_utc":t.isoformat(),"natural_swe_mm":None,
                             "technical_swe_mm":None,"total_swe_mm":None,"melt_mm":None,"depth_cm":None})
                continue
            natural,technical,melt=r
            total=natural+technical
            rows.append({"interval_start_utc":t.isoformat(),"natural_swe_mm":natural,
                         "technical_swe_mm":technical,"total_swe_mm":total,"melt_mm":melt,
                         "depth_cm":100*total/rho if rho else None})
        out[name]={"degree_day_factor_mm_per_c_day":ddf,"rows":rows}
    return {"schema":"alp-pack-scenario/1","basis":spec["basis"],"scenarios":out,
            "assumed_density_kg_m3":rho,"actual_snow_depth_cm":None,"actual_production":None,
            "opening_probability":None,"calibrated":False,
            "warning":"Degree-day sensitivity only. Proportional melt of natural/technical SWE, immediate drainage, no refreezing, radiation balance, redistribution, compaction or density evolution. Unknown propagates."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=a.input.read_bytes()
    result=simulate(json.loads(raw))
    result["input_sha256"]=hashlib.sha256(raw).hexdigest()
    a.out.write_text(json.dumps(result,allow_nan=False,indent=2)+"\n")
    print(json.dumps({"scenarios":len(result["scenarios"]),"calibrated":False}))


if __name__=="__main__":
    main()
