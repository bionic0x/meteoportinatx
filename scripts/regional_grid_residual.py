#!/usr/bin/env python3
"""ECMWF ENS residual-orography sensitivity pilot, station points, no skill claim."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
import regional_grid_5d as grid
import regional_grid_ensemble as ens
sys.path.insert(0,str(grid.ROOT/"src"))
from relieve_prevision import factores, barrera_nodo

MODEL="ecmwf_ifs025_ensemble"
N=51
FIELDS={"snowfall":"cm","wind_speed_700hPa":"km/h","wind_direction_700hPa":"°",
        "surface_pressure":"hPa","geopotential_height_700hPa":"m"}
STATIONS=("est_masella","est_la_molina","est_gv_pas","est_gv_soldeu","est_arcalis",
          "est_pal_arinsal","est_font_romeu","est_les_angles","est_formigueres","est_porte")
UTC=dt.timezone.utc

def parse_fields(r):
    ts,snow=ens.member_series(r,MODEL,N)
    h,u=r["hourly"],r["hourly_units"]
    data={"snowfall":snow}
    for var,unit in FIELDS.items():
        if var=="snowfall": continue
        members={}
        for k,v in h.items():
            m=re.fullmatch(re.escape(var)+r"_member(\d+)(?:_([a-z0-9_]+))?",k)
            if k in (var,var+"_"+MODEL): mid="base"
            elif m and m.group(2) in (None,MODEL): mid=int(m.group(1))
            else: continue
            if mid in members or not isinstance(v,list) or len(v)!=len(ts) or u.get(k)!=unit:
                raise ValueError("invalid series or unit: "+var)
            members[mid]=v
        if set(members)!=set(snow): raise ValueError("roster mismatch: "+var)
        data[var]=members
    return ts,data

def node_check(r,s,doc):
    loc=[r.get(k) for k in ("latitude","longitude","elevation")]
    if not all(grid.finite(v) for v in loc): return {"eligible":False,"reason":"location missing"}
    la,lo,z=loc
    qla,qlo=round(la*4)/4,round(lo*4)/4
    if abs(qla-la)>1e-4 or abs(qlo-lo)>1e-4: return {"eligible":False,"reason":"not native quarter-degree coordinate"}
    expected=doc["relieve_residual"]["orografia_modelo_nodos_m"].get(f"{qla},{qlo}")
    if not grid.finite(expected) or abs(expected-z)>1: return {"eligible":False,"reason":"native surface mismatch","returned_m":z,"reference_m":expected}
    b=barrera_nodo(s,la,lo)
    if b["estado"]!="OK" or b["nodo_tras_barrera"]: return {"eligible":False,"reason":"barrier unknown or >=300m","barrier":b}
    return {"eligible":True,"location":loc,"barrier":b}

def stats(values):
    if not values: return None
    return {"n":len(values),**{f"p{int(q*100)}":round(ens.quantile(values,q),2) for q in (.1,.5,.9)}}

def paired(ts,data,start,end,z,s,doc):
    hours=int((end-start).total_seconds()/3600)
    expected=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,hours+1)]
    ix={t:i for i,t in enumerate(ts)}
    if any(t not in ix for t in expected): return {"status":"UNKNOWN","reason":"missing time"}
    ids=[ix[t] for t in expected]
    base=[]; corrected=[]; members=[]; reasons={}
    for mid in sorted(data["snowfall"],key=str):
        raw=adj=0.0; reason=None
        for i in ids:
            snow=data["snowfall"][mid][i]
            if not grid.finite(snow) or snow<0: reason="invalid snowfall";break
            if snow==0: continue
            w,d,p,h=[data[k][mid][i] for k in ("wind_speed_700hPa","wind_direction_700hPa","surface_pressure","geopotential_height_700hPa")]
            if not all(grid.finite(v) for v in (w,d,p,h)) or not (0<=w<=400 and 0<=d<=360 and 700<=p<=1100 and h>=z):
                reason="invalid above-ground 700hPa forcing";break
            f=factores(s,doc,d,w)["C"]
            if not grid.finite(f) or not .7<=f<=2: reason="invalid residual factor";break
            raw+=snow;adj+=snow*f
        if reason:
            reasons[reason]=reasons.get(reason,0)+1
        else:
            base.append(raw);corrected.append(adj);members.append({"id":str(mid),"raw_cm":raw,"sensitivity_cm":adj})
    return {"status":"COMPLETE" if len(base)==N else "UNKNOWN","complete_members":len(base),"rejected":reasons,
            "raw":stats(base) if len(base)==N else None,"residual_sensitivity":stats(corrected) if len(base)==N else None,
            "paired_delta":stats([b-a for a,b in zip(base,corrected)]) if len(base)==N else None,"members":members}

def capture(out):
    out.mkdir(parents=True,exist_ok=True)
    docpath=grid.ROOT/"src/pirineo_orografia.json"
    doc=json.loads(docpath.read_text())
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"experimental":True,"model":MODEL,"cycle_utc":None,"start":start.isoformat(),"end":end.isoformat(),
            "relief_sha256":hashlib.sha256(docpath.read_bytes()).hexdigest(),"stations":{},
            "note":"Paired sensitivity only: provider snowfall multiplied by repository residual precipitation factor. No phase/SLR recalculation, no local-altitude prediction, no independent validation. Same member/request, hourly end-time forcing proxy."}
    for sid in STATIONS:
        s=doc["puntos"][sid]
        q=urlencode({"latitude":s["lat"],"longitude":s["lon"],"elevation":"nan","cell_selection":"nearest",
                     "hourly":",".join(FIELDS),"models":MODEL,"timezone":"GMT","forecast_days":5,"wind_speed_unit":"kmh"})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q
        r={"url":url,"requested_utc":dt.datetime.now(UTC).isoformat(),"status":"UNKNOWN"}
        report["stations"][sid]=r
        try:
            raw=grid.read_with_retry(url,r)
            if len(raw)>20_000_000: raise ValueError("oversized")
            f=out/(sid+".json");f.write_bytes(raw)
            r.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            payload=json.loads(raw)
            ts,data=parse_fields(payload)
            eligibility=node_check(payload,s,doc)
            r["node_check"]=eligibility
            if eligibility["eligible"]:
                r.update(paired(ts,data,start,end,eligibility["location"][2],s,doc))
        except Exception as e:
            r["error"]=str(e)
        r["retrieved_utc"]=dt.datetime.now(UTC).isoformat()
        time.sleep(.5)
    grid.write_json(out/"manifest.json",report)
    compact={k:{a:b for a,b in v.items() if a not in ("members","url","attempts")} for k,v in report["stations"].items()}
    print(json.dumps({"period":[report["start"],report["end"]],"stations":compact},ensure_ascii=False,allow_nan=False))
    return any(r["status"]=="COMPLETE" for r in report["stations"].values())

def selftest():
    doc={"modelo":{"U_ref_ms":14}}
    s={"p_oro_mmh":[3]*16,"p_oro_residual_mmh":[1]*16}
    a=dt.datetime(2026,12,20,tzinfo=UTC);b=a+dt.timedelta(hours=1)
    ts=["2026-12-20T01:00"]
    data={k:{m:[v] for m in range(N)} for k,v in zip(FIELDS,(10,50.4,315,850,3000))}
    r=paired(ts,data,a,b,1800,s,doc)
    assert r["status"]=="COMPLETE" and r["raw"]["p50"]==10
    assert 11<r["residual_sensitivity"]["p50"]<12
    data["wind_speed_700hPa"][0]=[None]
    r=paired(ts,data,a,b,1800,s,doc)
    assert r["status"]=="UNKNOWN" and r["complete_members"]==50 and r["raw"] is None
    assert not node_check({"latitude":42.5,"longitude":2,"elevation":1},s,{"relieve_residual":{"orografia_modelo_nodos_m":{"42.5,2.0":1827}}})["eligible"]
    print("residual sensitivity selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-residual-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: raise SystemExit(0 if capture(a.out) else 2)
