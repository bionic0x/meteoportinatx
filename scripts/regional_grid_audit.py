#!/usr/bin/env python3
"""Replay an immutable regional-grid capture, audit coverage and diagnose Tw.
Deterministic, fixed-height point maps; no ensemble, no interpolation across terrain.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import sys
import regional_grid_5d as grid

sys.path.insert(0,str(grid.ROOT/"src"))
from weather_core import wet_bulb_psychro

def digest(data):
    return hashlib.sha256(data).hexdigest()

def restore(root, manifest):
    groups={}
    checked=0
    for rec in manifest["receipts"]:
        if "file" not in rec:
            continue
        name=rec["file"]
        if Path(name).name!=name:
            raise ValueError("invalid receipt path")
        data=(root/name).read_bytes()
        if digest(data)!=rec["sha256"]:
            raise ValueError("SHA-256 mismatch: "+name)
        checked+=1
        if rec["status"] not in ("OK","PARTIAL"):
            continue
        rows=json.loads(data)
        start=rec["start"]
        if not isinstance(start,int) or start<0 or start+len(rows)>len(grid.POINTS):
            raise ValueError("invalid batch")
        group=groups.setdefault((rec["model"],rec["tag"]),[None]*len(grid.POINTS))
        for j,r in enumerate(rows):
            if isinstance(r,dict) and isinstance(r.get("hourly",{}).get("time"),list):
                if group[start+j] is not None:
                    raise ValueError("overlapping receipt batches")
                group[start+j]=r
    return groups,checked

def duplicate_audit(rows):
    coords=Counter()
    series=Counter()
    offsets=[]
    for i,r in enumerate(rows):
        if not r: continue
        lat,lon=r.get("latitude"),r.get("longitude")
        if grid.finite(lat) and grid.finite(lon):
            coords[(round(lat,5),round(lon,5))]+=1
            qlat,qlon=grid.POINTS[i]
            offsets.append(math.hypot((lat-qlat)*111.2,(lon-qlon)*111.2*math.cos(math.radians(qlat))))
        # Identical entire hourly payload, not proof of identical native model cells.
        series[digest(json.dumps(r["hourly"],sort_keys=True,separators=(",",":")).encode())]+=1
    return {"responses":sum(r is not None for r in rows),"unique_reported_coordinates":len(coords),
            "coordinate_multiplicity":dict(Counter(coords.values())),
            "unique_hourly_payloads":len(series),"max_requested_offset_km":round(max(offsets),2) if offsets else None}

def val(r,key,i,unit):
    if r.get("hourly_units",{}).get(key)!=unit: return None
    a=r.get("hourly",{}).get(key,[])
    return a[i] if i<len(a) and grid.finite(a[i]) else None

def vapor(t,rh):
    return rh/100*6.112*math.exp(17.67*t/(t+243.5))

def tw_at(r,i,z):
    # All interpolated values come from the same raw pressure-profile response.
    if not r or not grid.finite(r.get("elevation")) or z<r["elevation"]: return None
    ps=val(r,"surface_pressure",i,"hPa")
    if ps is None or not 300<=ps<=1100: return None
    levels=[]
    for p in grid.LEVELS:
        h=val(r,f"geopotential_height_{p}hPa",i,"m")
        t=val(r,f"temperature_{p}hPa",i,"°C")
        rh=val(r,f"relative_humidity_{p}hPa",i,"%")
        if p>ps or h is None or h<r["elevation"] or t is None or not -100<t<60 or rh is None or not 0<rh<=100:
            levels.append(None)
        else:
            levels.append((h,t,vapor(t,rh),p))
    for a,b in zip(levels,levels[1:]):
        if a is None or b is None: continue
        h,t,e,p=a; h2,t2,e2,p2=b
        if not h<=z<=h2 or h2<=h: continue
        f=(z-h)/(h2-h)
        tz=t+f*(t2-t); ez=e+f*(e2-e)
        pz=math.exp(math.log(p)+f*(math.log(p2)-math.log(p)))
        if not 0<ez<pz: return None
        g=math.log(ez/6.112)
        dew=243.5*g/(17.67-g)
        return wet_bulb_psychro(tz,min(tz,dew),pz)
    return None

def day_indices(r,day):
    if not r: return []
    ts=r.get("hourly",{}).get("time",[])
    start=dt.datetime.fromisoformat(day).replace(tzinfo=grid.ZONE).astimezone(dt.timezone.utc)
    expected={(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(grid.expected_hours(day))}
    ids=[i for i,t in enumerate(ts) if t in expected]
    return ids if len(ids)==len(expected) and {ts[i] for i in ids}==expected else []

def audit(root,out):
    out.mkdir(parents=True,exist_ok=True)
    m=json.loads((root/"manifest.json").read_text())
    if m["points"]!=[list(p) for p in grid.POINTS]: raise ValueError("grid mismatch")
    groups,n=restore(root,m)
    report={"source_manifest_sha256":digest((root/"manifest.json").read_bytes()),
            "verified_receipts":n,"receipt_states":dict(Counter(r["status"] for r in m["receipts"])),
            "dates":m["dates_local"],"models":{},"tw":{},"cycle_utc":None}
    for model,rec in m["models"].items():
        rows=groups.get((model,"surface"),[None]*len(grid.POINTS))
        summary=duplicate_audit(rows)
        summary["daily"]={}
        for day,fields in rec["daily"].items():
            summary["daily"][day]={}
            for key,entry in fields.items():
                values=[grid.daily(r,day,key) for r in rows]
                if values!=entry["values"]: raise ValueError("daily replay mismatch")
                valid=[v for v in values if grid.finite(v)]
                summary["daily"][day][key]={"n":len(valid),"min":min(valid) if valid else None,
                                            "max":max(valid) if valid else None}
        report["models"][model]=summary
    rows=groups.get(("ecmwf_ifs025","profile"),[None]*len(grid.POINTS))
    report["profiles"]=duplicate_audit(rows)
    for z in (2000,2500):
        report["tw"][str(z)]={}
        for day in m["dates_local"]:
            hours={-2:[],-4:[]}
            complete=0
            for r in rows:
                ids=day_indices(r,day)
                vals=[tw_at(r,i,z) for i in ids]
                valid=bool(vals) and all(grid.finite(v) for v in vals)
                complete+=int(valid)
                for threshold in hours:
                    hours[threshold].append(sum(v<=threshold for v in vals) if valid else None)
            entry={"complete_points":complete}
            for threshold,values in hours.items():
                key=f"tw{abs(threshold)}_{z}m"
                grid.SPECS[key]=(f"Horas Tw <= {threshold} C a {z} m","h",(0,4,8,12,16,20,24))
                if any(grid.finite(v) for v in values): grid.map_svg(out,"ecmwf_ifs025",day,key,values)
                entry[key]=values
            report["tw"][str(z)][day]=entry
    grid.write_json(out/"audit.json",report)
    compact={**report,"tw":{z:{d:e["complete_points"] for d,e in days.items()} for z,days in report["tw"].items()}}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))

def selftest():
    h={"surface_pressure":[850],"geopotential_height_850hPa":[1500],"geopotential_height_700hPa":[3000],
       "temperature_850hPa":[0],"temperature_700hPa":[-10],"relative_humidity_850hPa":[100],
       "relative_humidity_700hPa":[100]}
    u={k:("hPa" if k=="surface_pressure" else "m" if k.startswith("geopotential") else "°C" if k.startswith("temperature") else "%") for k in h}
    r={"elevation":1500,"hourly":h,"hourly_units":u}
    assert -5<tw_at(r,0,2000)<-2
    assert tw_at(r,0,1400) is None and tw_at(r,0,3500) is None
    h["surface_pressure"]=[800]
    assert tw_at(r,0,2000) is None
    h["surface_pressure"]=[850]
    h["temperature_700hPa"]=[None]
    assert tw_at(r,0,2000) is None
    assert duplicate_audit([None]*60)["responses"]==0
    print("audit selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("regional-grid-evidence"))
    p.add_argument("--out",type=Path,default=Path("regional-grid-audit"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: audit(a.source,a.out)
