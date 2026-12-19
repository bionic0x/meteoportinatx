#!/usr/bin/env python3
"""Experimental ECMWF ENS phase diagnosis at fixed heights, native precipitation weights.
No recalculated snow depth, no inferred station precipitation, no calibrated probability.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlencode

import regional_grid_5d as grid
import regional_grid_slr as slr
from alp_microclimate import column, interpolate, MAX_GAP
sys.path.insert(0,str(grid.ROOT/"src"))
import pirineo_fase as phase
from weather_core import wet_bulb_psychro

MODEL=slr.MODEL
N=slr.N
UTC=dt.timezone.utc
LEVELS=(1000,925,850,800,750,700,650,600,500)
FIELDS={"snowfall":"cm","precipitation":"mm","snowfall_water_equivalent":"mm",
        "temperature_2m":"°C","relative_humidity_2m":"%","surface_pressure":"hPa",
        **{f"{v}_{p}hPa":unit for p in LEVELS for v,unit in (
            ("temperature","°C"),("relative_humidity","%"),("geopotential_height","m"))}}
NODES=((42.5,2.0),(42.5,1.5),(42.25,2.0))
HEIGHTS=(1500,1800,2000,2100,2400,2500)
CATEGORIES=("nieve","mixta","lluvia","lluvia_engelante","llovizna_engelante",
            "hielo_granulado_posible","UNKNOWN")

def profile(row,i,z):
    surface=row["elevation"]
    if z<surface+2: return None,"BELOW_MODEL_SURFACE"
    ps=row["hourly"]["surface_pressure"][i]
    if not grid.finite(ps) or not 500<ps<=1100: return None,"SURFACE_PRESSURE"
    pts=column(row,MODEL,i)
    # No missing above-ground level, no gap wider than the existing ALP gate.
    expected={"surface"}|{str(p) for p in LEVELS if p<ps}
    if not pts or {p[4] for p in pts}!=expected: return None,"MISSING_LEVEL"
    if any(b[0]-a[0]>MAX_GAP for a,b in zip(pts,pts[1:])): return None,"VERTICAL_GAP"
    if interpolate(pts,z) is None: return None,"OUTSIDE_COLUMN"
    nodes=[{"z":h,"T":t,"RH":phase.rh_desde_td(t,td),
            "Tw":wet_bulb_psychro(t,td,p),"p":p,"sfc":lev=="surface"} for h,t,td,p,lev in pts]
    return nodes,None

def classify(row,i,z):
    h=row["hourly"]
    pr=h["precipitation"][i]
    if not grid.finite(pr) or pr<0: return "UNKNOWN","MISSING_PRECIP",None
    if z<row["elevation"]+2: return "UNKNOWN","BELOW_MODEL_SURFACE",pr
    if pr<phase.PR_MIN: return "DRY_OR_TRACE",None,pr
    nodes,reason=profile(row,i,z)
    if nodes is None: return "UNKNOWN",reason,pr
    cloud=phase.capas_nubosas(nodes)
    ice=phase.glaciacion(cloud,pr)
    d=phase.fase_en_cota(nodes,z,pr,ice,cloud)
    kind=d.get("fase","UNKNOWN")
    # Positive native precipitation with no precipitation diagnosed at target altitude
    # is not evidence that local precipitation is zero.
    if kind not in CATEGORIES: return "UNKNOWN","PHASE_OR_CLOUD_CONFLICT",pr
    return kind,("PHASE_AMBIGUOUS" if kind=="UNKNOWN" else None),pr

def diagnose(ts,data,loc,start,end):
    n=int((end-start).total_seconds()/3600)
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,n+1)]
    ix={t:i for i,t in enumerate(ts)}
    if any(t not in ix for t in expected): return {"state":"UNKNOWN","reason":"missing interval"}
    ids=[ix[t] for t in expected]
    result={}
    members=[]
    for mid in sorted(data["snowfall"],key=str):
        h={k:v[mid] for k,v in data.items()}
        row={"elevation":loc[2],"hourly":{"time":ts,**h},"hourly_units":FIELDS}
        members.append((mid,row))
    for z in HEIGHTS:
        reasons=Counter(); counts=Counter(); wet=0; unknown_precip=0; all_members=[]
        for mid,row in members:
            weights=Counter(); member_counts=Counter(); member_missing=False
            for i in ids:
                kind,reason,pr=classify(row,i,z)
                counts[kind]+=1
                member_counts[kind]+=1
                if reason: reasons[reason]+=1
                if pr is None:
                    unknown_precip+=1;member_missing=True
                elif pr>=phase.PR_MIN:
                    wet+=1;weights[kind]+=pr
            all_members.append({"id":str(mid),"native_precip_mm_by_phase":dict(weights),
                                "hour_counts":dict(member_counts),"missing_precip":member_missing})
        complete=[m for m in all_members if not m["missing_precip"]]
        # Conditional native precipitation mass fractions; no assignment of mixed/unknown mass to snow.
        fractions=[]
        for m in complete:
            w=m["native_precip_mm_by_phase"]; total=sum(w.values())
            if total>0 and z>=loc[2]+2:
                fractions.append(100*w.get("nieve",0)/total)
        result[str(z)]={"expected_member_hours":N*n,"counts":dict(counts),"native_wet_member_hours":wet,
                        "missing_precip_member_hours":unknown_precip,"reasons":dict(reasons),
                        "wet_phase_coverage_pct":None,
                        "conditional_native_snow_mass_fraction":slr.residual.stats(fractions) if len(fractions)==N else None,
                        "members_with_mass_fraction":len(fractions),"members":all_members}
        known=sum(counts.get(c,0) for c in CATEGORIES if c!="UNKNOWN")
        result[str(z)]["wet_phase_coverage_pct"]=round(100*known/wet,2) if wet else None
    return {"state":"DIAGNOSTIC","heights":result}

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"experimental":True,"model":MODEL,"cycle_utc":None,"start":start.isoformat(),"end":end.isoformat(),
            "max_gap_m":MAX_GAP,"nodes":{},"note":"Phase at hypothetical elevations over native model column. Precipitation weights are native surface mass, not local accumulation. No snow depth conversion. UNKNOWN and mixed retained."}
    for lat,lon in NODES:
        key=f"{lat},{lon}"
        rec={"state":"UNKNOWN","requested_utc":dt.datetime.now(UTC).isoformat()}
        report["nodes"][key]=rec
        q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest",
                     "models":MODEL,"hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":5})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q
        rec["url"]=url
        try:
            raw=grid.read_with_retry(url,rec)
            if len(raw)>20_000_000: raise ValueError("oversized")
            f=out/f"{lat}-{lon}.json";f.write_bytes(raw)
            rec.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            payload=json.loads(raw)
            loc=[payload.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or abs(loc[0]-lat)>1e-4 or abs(loc[1]-lon)>1e-4:
                raise ValueError("native node mismatch")
            rec["location"]=loc
            ts,data=slr.parse(payload,FIELDS)
            rec.update(diagnose(ts,data,loc,start,end))
        except Exception as e:
            rec["error"]=str(e)
        rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
        time.sleep(2)
    grid.write_json(out/"manifest.json",report)
    compact={}
    for k,r in report["nodes"].items():
        compact[k]={a:b for a,b in r.items() if a not in ("heights","url","attempts")}
        if "heights" in r:
            compact[k]["heights"]={z:{a:b for a,b in h.items() if a!="members"} for z,h in r["heights"].items()}
    print(json.dumps({"period":[report["start"],report["end"]],"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r["state"]=="DIAGNOSTIC" for r in report["nodes"].values())

def selftest():
    row={"elevation":1827,"hourly":{"precipitation":[1,0,None]}}
    assert classify(row,0,1500)==("UNKNOWN","BELOW_MODEL_SURFACE",1)
    assert classify(row,1,2000)==("DRY_OR_TRACE",None,0)
    assert classify(row,2,2000)==("UNKNOWN","MISSING_PRECIP",None)
    assert profile({"elevation":1827},0,1500)==(None,"BELOW_MODEL_SURFACE")
    print("phase selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-phase-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: raise SystemExit(0 if main(a.out) else 2)
