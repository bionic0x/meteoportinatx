#!/usr/bin/env python3
"""Paired ECMWF ENS SLR sensitivity at native model surface, experimental only."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.error import HTTPError
import regional_grid_5d as grid
import regional_grid_ensemble as ens
import regional_grid_residual as residual

sys.path.insert(0,str(grid.ROOT/"src"))
from pirineo import kuchera_slr
from relieve_prevision import factores

MODEL=residual.MODEL
N=residual.N
UTC=dt.timezone.utc
LEVELS=(850,700,600,500)
SWE="snowfall_water_equivalent"
FIELDS={**residual.FIELDS,"precipitation":"mm","temperature_2m":"°C",
        **{f"{v}_{p}hPa":unit for p in LEVELS for v,unit in (("temperature","°C"),("geopotential_height","m"))}}
STATIONS=residual.STATIONS

def parse(row,fields):
    ts,snow=ens.member_series(row,MODEL,N)
    result={"snowfall":snow}
    h,u=row["hourly"],row["hourly_units"]
    for var,unit in fields.items():
        if var=="snowfall": continue
        members={}
        for key,series in h.items():
            m=re.fullmatch(re.escape(var)+r"_member(\d+)(?:_([a-z0-9_]+))?",key)
            if key in (var,var+"_"+MODEL): mid="base"
            elif m and m.group(2) in (None,MODEL): mid=int(m.group(1))
            else: continue
            if mid in members or not isinstance(series,list) or len(series)!=len(ts) or u.get(key)!=unit:
                raise ValueError("invalid series/unit: "+var)
            members[mid]=series
        if set(members)!=set(snow): raise ValueError("member roster mismatch: "+var)
        result[var]=members
    return ts,result

def ratio(data,mid,i,z):
    ps=data["surface_pressure"][mid][i]
    if not grid.finite(ps) or not 500<ps<=1100: return None
    t=data["temperature_2m"][mid][i]
    if not grid.finite(t) or not -100<t<60: return None
    valid=[t] if 500<=ps<=850 else []
    previous=z+2
    for p in LEVELS:
        if p>=ps: continue
        h=data[f"geopotential_height_{p}hPa"][mid][i]
        a=data[f"temperature_{p}hPa"][mid][i]
        if not grid.finite(h) or h<=previous or not grid.finite(a) or not -100<a<60:
            return None
        previous=h
        valid.append(a)
    if len(valid)<2: return None
    return kuchera_slr(max(valid)+273.15)

def paired(ts,data,start,end,z,s,doc,eligible):
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M")
              for i in range(1,int((end-start).total_seconds()/3600)+1)]
    index={t:i for i,t in enumerate(ts)}
    if any(t not in index for t in expected): return {"state":"UNKNOWN","reason":"missing interval"}
    ids=[index[t] for t in expected]
    rows=[]; errors={}; corr_errors=0
    direct=SWE in data
    for mid in sorted(data["snowfall"],key=str):
        totals={"raw_cm":0.0,"swe_mm":0.0,"adaptive_cm":0.0,"adaptive_residual_cm":0.0}
        reason=None; correction_ok=eligible
        for i in ids:
            snow=data["snowfall"][mid][i];pr=data["precipitation"][mid][i]
            swe=data[SWE][mid][i] if direct else snow/.7 if grid.finite(snow) else None
            if not all(grid.finite(v) for v in (snow,pr,swe)) or min(snow,pr,swe)<0:
                reason="missing or negative mass";break
            # Rounded provider snowfall and SWE can differ slightly.
            if swe>pr+0.15 or abs(snow-.7*swe)>.15:
                reason="inconsistent water budget or conversion";break
            totals["raw_cm"]+=snow;totals["swe_mm"]+=swe
            if swe==0: continue
            slr=ratio(data,mid,i,z)
            if not grid.finite(slr):
                reason="missing admissible temperature profile";break
            local=swe*slr/10
            totals["adaptive_cm"]+=local
            if correction_ok:
                w,d,p,h=[data[k][mid][i] for k in ("wind_speed_700hPa","wind_direction_700hPa","surface_pressure","geopotential_height_700hPa")]
                f=factores(s,doc,d,w)["C"] if all(grid.finite(v) for v in (w,d,p,h)) and 0<=w<=400 and 0<=d<=360 and p>=700 and h>=z else None
                if grid.finite(f) and .7<=f<=2:
                    totals["adaptive_residual_cm"]+=local*f
                else:
                    correction_ok=False
        if reason:
            errors[reason]=errors.get(reason,0)+1
        else:
            if not correction_ok:
                totals["adaptive_residual_cm"]=None
                if eligible: corr_errors+=1
            rows.append({"id":str(mid),**totals})
    result={"state":"COMPLETE" if len(rows)==N else "UNKNOWN","complete_members":len(rows),
            "rejections":errors,"correction_rejections":corr_errors,"swe_source":"native field" if direct else "derived: provider snowfall_cm / 0.7",
            "members":rows}
    for key in ("raw_cm","swe_mm","adaptive_cm","adaptive_residual_cm"):
        values=[r[key] for r in rows]
        result[key]=residual.stats(values) if len(values)==N and all(grid.finite(v) for v in values) else None
    return result

def candidate_audit(s,doc):
    return [{"node":k,"barrier_m":v,"native_elevation_m":doc["relieve_residual"]["orografia_modelo_nodos_m"].get(k),
             "passes_barrier_only":v<300} for k,v in sorted(s.get("barrera_nodos",{}).items())]

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    path=grid.ROOT/"src/pirineo_orografia.json"
    doc=json.loads(path.read_text())
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"experimental":True,"model":MODEL,"cycle_utc":None,"start":start.isoformat(),"end":end.isoformat(),
            "relief_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"stations":{},
            "note":"Kuchera sensitivity of provider solid mass at native elevation, not a phase reclassification or station altitude prediction. Native SWE requested; derived SWE fallback explicitly marked. Residual factor only at accepted native nodes."}
    for sid in STATIONS:
        s=doc["puntos"][sid]
        result={"state":"UNKNOWN","candidate_nodes":candidate_audit(s,doc),"requests":[]}
        report["stations"][sid]=result
        try:
            # Try native SWE; a provider rejection or missing field permits a separate derived diagnostic.
            for direct in (True,False):
                fields={**FIELDS,**({SWE:"mm"} if direct else {})}
                q=urlencode({"latitude":s["lat"],"longitude":s["lon"],"elevation":"nan","cell_selection":"nearest",
                             "hourly":",".join(fields),"models":MODEL,"timezone":"GMT","forecast_days":5,"wind_speed_unit":"kmh"})
                url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q
                rec={"url":url,"direct_swe_requested":direct,"requested_utc":dt.datetime.now(UTC).isoformat()}
                result["requests"].append(rec)
                try:
                    raw=grid.read_with_retry(url,rec)
                    if len(raw)>20_000_000: raise ValueError("oversized")
                    file=f"{sid}-{'native' if direct else 'derived'}.json"
                    (out/file).write_bytes(raw)
                    rec.update(file=file,sha256=hashlib.sha256(raw).hexdigest())
                    payload=json.loads(raw)
                    ts,data=parse(payload,fields)
                    rec["status"]="OK"
                    break
                except (HTTPError,ValueError,TypeError,KeyError) as e:
                    rec.update(status="UNKNOWN",error=str(e))
                    if not direct: raise
                    if isinstance(e,HTTPError) and e.code not in (400,422): raise
                finally: rec["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
            check=residual.node_check(payload,s,doc)
            result["node_check"]=check
            loc=[payload.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc): raise ValueError("missing native location")
            result["returned_location"]=loc
            result.update(paired(ts,data,start,end,loc[2],s,doc,check["eligible"]))
        except Exception as e:
            result["error"]=str(e)
        time.sleep(.5)
    grid.write_json(out/"manifest.json",report)
    compact={k:{a:b for a,b in v.items() if a not in ("members","requests")} for k,v in report["stations"].items()}
    print(json.dumps({"period":[report["start"],report["end"]],"stations":compact},ensure_ascii=False,allow_nan=False))
    return any(s["state"]=="COMPLETE" for s in report["stations"].values())

def selftest():
    a=dt.datetime(2026,12,20,tzinfo=UTC);b=a+dt.timedelta(hours=1)
    ts=["2026-12-20T01:00"]
    base={"snowfall":7,"precipitation":10,"surface_pressure":800,"temperature_2m":-4,
          "temperature_850hPa":0,"temperature_700hPa":-10,"temperature_600hPa":-15,"temperature_500hPa":-20,
          "geopotential_height_850hPa":1400,"geopotential_height_700hPa":3000,
          "geopotential_height_600hPa":4200,"geopotential_height_500hPa":5500,
          "wind_speed_700hPa":50.4,"wind_direction_700hPa":315}
    data={k:{m:[v] for m in range(N)} for k,v in base.items()}
    doc={"modelo":{"U_ref_ms":14}}
    s={"p_oro_mmh":[3]*16,"p_oro_residual_mmh":[1]*16}
    r=paired(ts,data,a,b,1800,s,doc,True)
    assert r["state"]=="COMPLETE" and r["swe_mm"]["p50"]==10
    assert r["adaptive_cm"]["p50"]==14 and r["adaptive_residual_cm"]["p50"]>14
    data["temperature_700hPa"][0]=[None]
    assert paired(ts,data,a,b,1800,s,doc,True)["state"]=="UNKNOWN"
    data["temperature_700hPa"][0]=[-10]
    data["precipitation"][0]=[1]
    assert paired(ts,data,a,b,1800,s,doc,True)["rejections"]["inconsistent water budget or conversion"]==1
    print("SLR sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-slr-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: raise SystemExit(0 if main(a.out) else 2)
