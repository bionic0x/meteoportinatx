#!/usr/bin/env python3
"""Frozen three-hour turbulent and radiative sensitivity; not an actual snow balance."""
import argparse
import json
import math
import statistics
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alp_microclimate import finite, interpolate
from geo05_grandvalira_native_coverage import sha, sample_column
from geo05_grandvalira_partition import axis
from geo05_grandvalira_forcing import forcing
from geo05_microclima import factor_viento

FILES={
    "forcing":("grandvalira-paired-forcing-50471532961.zip","819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"),
    "thermal":("grandvalira-thermal-replay-50322625501.zip","62ddb360a1d8ee0058317be7e8b59de0cba2b1c44f90f324c700c6d12ce1a5aa"),
    "radiative":("grandvalira-radiative-interval-50488304048.zip","84a9d2dced4e2ebee8013632250b138622a6d900fce1b172abcce4a1240d5a3b")}
MODEL="ecmwf_ifs025"
TIMES=tuple(datetime(2026,12,18,15,tzinfo=timezone.utc)+timedelta(hours=i) for i in range(4))
INTERVAL=["2026-12-18T15:00:00Z","2026-12-18T18:00:00Z"]
CP=1005.
LS=2.834e6
RD=287.05
RV=461.5
SIGMA=5.670374419e-8


def turbulent(t,td,p,w,ts,c):
    if not all(finite(x) for x in (t,td,p,w,ts,c)) or not -100<t<60 or not -110<td<=t or not 200<p<=1100 or not 0<=w<=225 or not -50<=ts<=0 or not 0<=c<=.02:
        raise ValueError("Invalid bulk flux state")
    ea=611.2*math.exp(17.67*td/(td+243.5))
    es=611.2*math.exp(22.46*ts/(ts+272.62))
    pa=p*100
    qa=.622*ea/(pa-.378*ea)
    qs=.622*es/(pa-.378*es)
    rho=(pa-ea)/(RD*(t+273.15))+ea/(RV*(t+273.15))
    mass=rho*c*w*(qa-qs)
    return rho*CP*c*w*(t-ts),LS*mass,mass


def radiative(x,ts):
    return .2*x["shortwave_mean"]+.99*(x["sky"]*x["longwave_grid_mean"]+
           (1-x["sky"])*SIGMA*263.15**4-SIGMA*(ts+273.15)**4)


def average(v):
    if len(v)!=4 or not all(finite(x) for x in v):
        raise ValueError("Four complete endpoints required")
    return (v[0]+2*v[1]+2*v[2]+v[3])/6


def stats(v):
    return {"count":len(v),"min":min(v),"median":statistics.median(v),"max":max(v),
            "positive":sum(x>0 for x in v)} if v else None


def load_common(root):
    z={}
    try:
        for k,(n,s) in FILES.items():
            p=root/n
            if sha(p.read_bytes())!=s:
                raise ValueError("Archive digest mismatch "+k)
            z[k]=zipfile.ZipFile(p)
            if z[k].testzip() is not None:
                raise ValueError("CRC mismatch "+k)
        f=json.loads(z["forcing"].read("receipt.json"))
        raw=z["thermal"].read("thermal-plan.json")
        p=json.loads(raw)
        r=json.loads(z["radiative"].read("radiative-interval.json"))
        if f["plan_sha256"]!=sha(raw) or any(r["source_sha256"][k]!=FILES[k][1] for k in ("forcing","thermal")) or r["interval_utc"]!=INTERVAL or f["models"][MODEL]["requested_cycle"]!="2026-12-18T06:00Z" or r["operational"] is not False:
            raise ValueError("Provenance mismatch")
        rs={x["osm_id"]:x for x in r["assets"]}
        assets=[s for s in p["samples"] if s["kind"]=="cannon"]
        if len(assets)!=573 or len(rs)!=573 or len(r["assets"])!=573 or set(rs)!={s["osm_id"] for s in assets}:
            raise ValueError("Inventory mismatch")
        rows={}
        common=[]
        misses=Counter()
        counts=Counter()
        rain={}
        for cell,c in f["models"][MODEL]["cells"].items():
            if "response_sha256" not in c:
                continue
            b=z["forcing"].read(f"{MODEL}-{cell.replace(':','-')}.json")
            if sha(b)!=c["response_sha256"]:
                raise ValueError("Response digest mismatch")
            row=json.loads(b)
            idx=axis(row)
            rows[cell]=(row,idx)
            rain[cell]=[forcing(row,MODEL,"rain",idx[t]) if t in idx else None for t in TIMES[1:]]
        for s in assets:
            a=rs[s["osm_id"]]
            if s["cell"] not in rows:
                misses["missing_endpoint"]+=4
                continue
            row,idx=rows[s["cell"]]
            if [row["latitude"],row["longitude"]]!=a["grid"]:
                raise ValueError("Grid mismatch")
            vals=[]
            for t in TIMES:
                if t not in idx:
                    misses["missing_endpoint"]+=1
                    continue
                i=idx[t]
                v=interpolate(sample_column(row,MODEL,i),s["z_m"]+2)
                w=forcing(row,MODEL,"wind_speed_10m",i)
                d=forcing(row,MODEL,"wind_direction_10m",i)
                if v is None or w is None or d is None:
                    misses["missing_native_thermal_or_wind"]+=1
                    continue
                counts["native_wind_endpoint"]+=1
                fac,flag=factor_viento(s["sx"],d)
                if flag:
                    misses["unsupported_sx_direction"]+=1
                    continue
                counts["sx_endpoint"]+=1
                vals.append((v["t_c"],v["td_c"],v["p_hpa"],w,w*fac))
            if len(vals)==4:
                common.append((s,a,vals))
        return common,counts,misses,rain
    finally:
        for v in z.values():
            v.close()


def run(root):
    common,counts,misses,rain=load_common(root)
    scenarios={}
    for ts in (-10,-5,0):
        for c in (.001,.002,.004):
            for wind,wi in (("raw",3),("sx",4)):
                h=[];le=[];mass=[];total=[];rad=[]
                for _,a,vals in common:
                    fl=[turbulent(v[0],v[1],v[2],v[wi],ts,c) for v in vals]
                    x,y,m=[average([v[i] for v in fl]) for i in range(3)]
                    rr=radiative(a,ts)
                    h.append(x);le.append(y);mass.append(m*10800);total.append(rr+x+y);rad.append(rr)
                scenarios[f"ts={ts};c={c};wind={wind}"]={"H_w_m2":stats(h),"LE_w_m2":stats(le),
                   "vapor_exchange_kg_m2":stats(mass),"rad_w_m2":stats(rad),"partial_w_m2":stats(total)}
    return {"schema":"geo05-turbulent-interval/1","operational":False,"interval_utc":INTERVAL,
            "source_sha256":{k:v[1] for k,v in FILES.items()},"expected_cannons":573,"common_assets":len(common),
            "counts":dict(counts),"missing_endpoint_reasons":dict(misses),"rain_grid_hourly_mm":rain,
            "scenarios":scenarios,"actual_melt":None,"actual_sublimation":None,
            "limitations":["Effective neutral bulk coefficients; mixed-height wind/temperature; no stability correction",
               "Ice-saturated snow and sublimation heat even at 0 C, not a wet-snow model",
               "Four endpoints trapezoid-integrated; no TPI correction, common raw/Sx support",
               "Fixed albedo 0.8, terrain brightness -10 C, no ground or rain heat, no cold content"]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps(d))
