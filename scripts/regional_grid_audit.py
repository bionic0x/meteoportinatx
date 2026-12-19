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
from alp_microclimate import column, interpolate, MAX_GAP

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

def tw_at(r,i,z,surface_anchor=False):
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
    # Match ALP's isobaric gap limit. The optional surface anchor is separate.
    pairs=[(a,b) for a,b in zip(levels,levels[1:])
           if a is not None and b is not None and 0 < b[0]-a[0] <= 1500]
    if surface_anchor:
        # Experimental variant: 2 m model surface to FIRST above-ground isobaric level.
        # Do not jump over a missing above-ground level or extrapolate below ground.
        ts=val(r,"temperature_2m",i,"°C")
        rhs=val(r,"relative_humidity_2m",i,"%")
        zs=r["elevation"]+2
        first=next((j for j,p in enumerate(grid.LEVELS) if p<=ps),None)
        top=levels[first] if first is not None else None
        if (top is not None and ts is not None and -100<ts<60 and rhs is not None
                and 0<rhs<=100 and 0<top[0]-zs<=1800 and top[3]<ps):
            pairs.insert(0,((zs,ts,vapor(ts,rhs),ps),top))
    for a,b in pairs:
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

def distance_km(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(*a,*b))
    x=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(x)))

def node(r):
    if r and grid.finite(r.get("latitude")) and grid.finite(r.get("longitude")):
        return (r["latitude"],r["longitude"])
    return None

def legacy_daily(row, day, key):
    h = (row or {}).get("hourly", {})
    ts, vs = h.get("time", []), h.get(key, [])
    # Use UTC timestamps so repeated local DST hours remain distinguishable.
    try:
        indices = [i for i,t in enumerate(ts) if dt.datetime.fromisoformat(t).replace(
            tzinfo=dt.timezone.utc).astimezone(grid.ZONE).date().isoformat()==day]
    except (TypeError, ValueError):
        return None
    start=dt.datetime.fromisoformat(day).replace(tzinfo=grid.ZONE).astimezone(dt.timezone.utc)
    expected={(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(grid.expected_hours(day))}
    if len(indices)!=len(expected) or {ts[i] for i in indices}!=expected:
        return None
    if (row or {}).get("hourly_units",{}).get(key)!=grid.SPECS[key][1]:
        return None
    if any(i>=len(vs) or not grid.finite(vs[i]) or vs[i]<0 for i in indices):
        return None
    a=[vs[i] for i in indices]
    if key=="wind_gusts_10m": return max(a)
    if key=="freezing_level_height": return sum(a)/len(a)
    return sum(a)

def archived_daily(r,day,key,schema):
    if schema==1:return legacy_daily(r,day,key)
    if schema==2:return grid.daily(r,day,key)
    raise ValueError("unsupported daily aggregation schema")

def peak(r,day,schema=1):
    v=archived_daily(r,day,"wind_gusts_10m",schema)
    if v is None: return None
    ids=day_indices(r,day)
    if schema==2:
        start=dt.datetime.fromisoformat(day).replace(tzinfo=grid.ZONE).astimezone(dt.timezone.utc)
        wanted={(start+dt.timedelta(hours=i+1)).strftime("%Y-%m-%dT%H:%M") for i in range(grid.expected_hours(day))}
        ids=[i for i,t in enumerate(r["hourly"]["time"]) if t in wanted]
    h=r["hourly"]
    ts=[h["time"][i] for i in ids if h["wind_gusts_10m"][i]==v]
    return {"gust_kmh":round(v,1),"valid_end_local":[dt.datetime.fromisoformat(t).replace(tzinfo=dt.timezone.utc).astimezone(grid.ZONE).isoformat() for t in ts]}

def station_proxies(groups,days,schema=1):
    doc=json.loads((grid.ROOT/"src/pirineo_orografia.json").read_text())
    stations=("est_masella","est_la_molina","est_gv_pas","est_gv_soldeu","est_arcalis",
              "est_pal_arinsal","est_font_romeu","est_pyrenees2000","est_les_angles",
              "est_formigueres","est_porte")
    result={"method":"nearest returned coordinate only; native model elevation, not lift or summit gust; no altitude adjustment",
            "models":{}}
    for model in grid.MODELS:
        rows=groups.get((model,"surface"),[])
        nodes=[(i,r,node(r)) for i,r in enumerate(rows) if node(r)]
        item={"stations":{},"domain_maxima":{}}
        for name in stations:
            s=doc["puntos"][name]; loc=(s["lat"],s["lon"])
            if not nodes:
                item["stations"][name]=None
                continue
            i,r,n=min(nodes,key=lambda x:distance_km(loc,x[2]))
            d=distance_km(loc,n)
            entry={"station_coordinates":loc,"model_coordinates":n,"distance_km":round(d,2),
                   "model_elevation_m":r.get("elevation"),"daily":{}}
            # 15 km is a display cutoff, not a local wind skill threshold.
            for day in days:
                entry["daily"][day]=peak(r,day,schema) if d<=15 else None
            item["stations"][name]=entry
        for day in days:
            candidates=[(peak(r,day,schema),n,r) for i,r,n in nodes]
            valid=[(p,n,r) for p,n,r in candidates if p is not None]
            if not valid:
                item["domain_maxima"][day]=None
                continue
            p,n,r=max(valid,key=lambda x:x[0]["gust_kmh"])
            item["domain_maxima"][day]={**p,"coordinates":n,"model_elevation_m":r.get("elevation"),
                "nearest_station":min(stations,key=lambda k:distance_km(n,(doc["puntos"][k]["lat"],doc["puntos"][k]["lon"])))}
        result["models"][model]=item
    return result

def compare_alp(rows, day, z):
    """Compare methods on unique returned coordinates, not requested grid duplicates."""
    by_node = {}
    conflicts = set()
    for r in rows:
        key = node(r)
        if key is None:
            continue
        physical = {k: r.get(k) for k in ("elevation", "hourly", "hourly_units", "utc_offset_seconds")}
        signature = digest(json.dumps(physical, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
        if key in by_node and by_node[key][0] != signature:
            conflicts.add(key)
        else:
            by_node[key] = (signature, r)
    result = {"unique_returned_coordinates": len(by_node),
              "conflicting_coordinates": len(conflicts),
              "eligible_coordinates": len(by_node) - len(conflicts),
              "expected_node_hours": (len(by_node) - len(conflicts)) * grid.expected_hours(day),
              "common": 0, "alp_only": 0, "regional_only": 0, "neither": 0,
              "tw_abs_difference_mean_c": None, "tw_abs_difference_max_c": None,
              "threshold_disagreements": {"-2": 0, "-4": 0}}
    diffs = []
    for key, (_, r) in by_node.items():
        if key in conflicts:
            continue
        ids = day_indices(r, day)
        if not ids:
            result["neither"] += grid.expected_hours(day)
            continue
        for i in ids:
            a = (interpolate(column(r, "ecmwf_ifs025", i), z) or {}).get("tw_c")
            v = tw_at(r, i, z)
            if grid.finite(a) and grid.finite(v):
                result["common"] += 1
                diffs.append(abs(a - v))
                for threshold in (-2, -4):
                    result["threshold_disagreements"][str(threshold)] += int((a <= threshold) != (v <= threshold))
            elif grid.finite(a):
                result["alp_only"] += 1
            elif grid.finite(v):
                result["regional_only"] += 1
            else:
                result["neither"] += 1
    if diffs:
        result["tw_abs_difference_mean_c"] = sum(diffs) / len(diffs)
        result["tw_abs_difference_max_c"] = max(diffs)
    return result


def audit(root,out):
    out.mkdir(parents=True,exist_ok=True)
    m=json.loads((root/"manifest.json").read_text())
    if m["points"]!=[list(p) for p in grid.POINTS]: raise ValueError("grid mismatch")
    schema=m.get("schema")
    if type(schema) is not int or schema not in (1,2):raise ValueError("unsupported capture schema")
    groups,n=restore(root,m)
    report={"source_manifest_sha256":digest((root/"manifest.json").read_bytes()),
            "capture_schema":schema,"daily_aggregation":"LEGACY_END_LABEL" if schema==1 else "PRECEDING_HOUR_CORRECTED",
            "verified_receipts":n,"receipt_states":dict(Counter(r["status"] for r in m["receipts"])),
            "dates":m["dates_local"],"models":{},"tw":{},"cycle_utc":None}
    for model,rec in m["models"].items():
        rows=groups.get((model,"surface"),[None]*len(grid.POINTS))
        summary=duplicate_audit(rows)
        summary["daily"]={}
        for day,fields in rec["daily"].items():
            summary["daily"][day]={}
            for key,entry in fields.items():
                values=[archived_daily(r,day,key,schema) for r in rows]
                if values!=entry["values"]: raise ValueError("daily replay mismatch")
                valid=[v for v in values if grid.finite(v)]
                summary["daily"][day][key]={"n":len(valid),"min":min(valid) if valid else None,
                                            "max":max(valid) if valid else None}
        report["models"][model]=summary
    rows=groups.get(("ecmwf_ifs025","profile"),[None]*len(grid.POINTS))
    report["profiles"]=duplicate_audit(rows)
    report["failed_receipts"]=[{k:r.get(k) for k in ("model","tag","start","status","error")} for r in m["receipts"] if r["status"]!="OK"]
    report["returned_units"]={f"{model}/{tag}":{key:sorted({str(r.get("hourly_units",{}).get(key)) for r in rr if r}) for key in (grid.SURFACE if tag=="surface" else grid.PROFILE)} for (model,tag),rr in groups.items()}
    report["max_isobaric_gap_m"]=1500
    report["tw_surface_anchor"]={}
    report["tw_surface_anchor_note"]="Experimental surface-to-first-isobar interpolation, maximum gap 1800 m; no extrapolation; baseline retained; no skill claim."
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
    for z in (2000,2500):
        report["tw_surface_anchor"][str(z)]={}
        for day in m["dates_local"]:
            complete=0
            counts={-2:[],-4:[]}
            fail=Counter()
            unique=set()
            paired_delta=[]
            for r in rows:
                ids=day_indices(r,day)
                vals=[tw_at(r,i,z,True) for i in ids]
                base=[tw_at(r,i,z) for i in ids]
                valid=bool(vals) and all(grid.finite(v) for v in vals)
                complete+=int(valid)
                if valid:
                    unique.add((r.get("latitude"),r.get("longitude")))
                for v,b in zip(vals,base):
                    if grid.finite(v) and grid.finite(b): paired_delta.append(abs(v-b))
                if not r: fail["missing_response"]+=1
                elif not ids: fail["incomplete_day"]+=1
                elif not grid.finite(r.get("elevation")): fail["missing_elevation"]+=1
                elif z<r["elevation"]+2: fail["target_below_surface_anchor"]+=1
                elif not valid: fail["missing_valid_bracket_or_units"]+=1
                for threshold in counts:
                    counts[threshold].append(sum(v<=threshold for v in vals) if valid else None)
            entry={"complete_points":complete,"unique_complete_coordinates":len(unique),
                   "failure_points":dict(fail),"paired_max_abs_delta_c":max(paired_delta) if paired_delta else None}
            for threshold,values in counts.items():
                key=f"tw{abs(threshold)}_{z}m_surface_anchor"
                grid.SPECS[key]=(f"Horas Tw <= {threshold} C a {z} m (anclaje experimental)","h",(0,4,8,12,16,20,24))
                if any(grid.finite(v) for v in values): grid.map_svg(out,"ecmwf_ifs025",day,key,values)
                entry[key]=values
            report["tw_surface_anchor"][str(z)][day]=entry
    report["alp_comparison"] = {str(z): {day: compare_alp(rows, day, z) for day in m["dates_local"]}
                                for z in (2000, 2500)}
    report["alp_comparison_note"] = f"ALP kernel default {MAX_GAP} m versus regional isobaric-only baseline; unique coordinates, conflicts excluded, no skill claim."
    report["wind_proxies"]=station_proxies(groups,m["dates_local"],schema)
    grid.write_json(out/"audit.json",report)
    compact={**report,"tw":{z:{d:e["complete_points"] for d,e in days.items()} for z,days in report["tw"].items()}}
    compact["tw_surface_anchor"]={z:{d:{k:v for k,v in e.items() if not k.startswith("tw")} for d,e in days.items()} for z,days in report["tw_surface_anchor"].items()}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))

def selftest():
    h={"surface_pressure":[850],"geopotential_height_850hPa":[1500],"geopotential_height_700hPa":[3000],
       "temperature_850hPa":[0],"temperature_700hPa":[-10],"relative_humidity_850hPa":[100],
       "relative_humidity_700hPa":[100]}
    u={k:("hPa" if k=="surface_pressure" else "m" if k.startswith("geopotential") else "°C" if k.startswith("temperature") else "%") for k in h}
    r={"elevation":1500,"hourly":h,"hourly_units":u}
    assert -5<tw_at(r,0,2000)<-2
    h["geopotential_height_700hPa"]=[3001]
    assert tw_at(r,0,2000) is None and tw_at(r,0,2000,True) is None
    h["geopotential_height_700hPa"]=[3000]
    assert tw_at(r,0,1400) is None and tw_at(r,0,3500) is None
    h["surface_pressure"]=[800]
    assert tw_at(r,0,2000) is None
    h["surface_pressure"]=[850]
    h["temperature_700hPa"]=[None]
    assert tw_at(r,0,2000) is None
    h.update(surface_pressure=[800],temperature_2m=[-1],relative_humidity_2m=[90],temperature_700hPa=[-10])
    u.update(temperature_2m="°C",relative_humidity_2m="%")
    assert tw_at(r,0,2000) is None
    assert grid.finite(tw_at(r,0,2000,True))
    assert tw_at(r,0,1400,True) is None
    h["temperature_700hPa"]=[None]
    assert tw_at(r,0,2000,True) is None
    assert duplicate_audit([None]*60)["responses"]==0
    assert distance_km((42,2),(42,2))==0
    assert 110<distance_km((42,2),(43,2))<112
    assert peak(None,"2026-12-19") is None
    missing = compare_alp([None] * 60, "2026-12-19", 2000)
    assert missing["expected_node_hours"] == 0 and missing["tw_abs_difference_mean_c"] is None
    a = {"latitude": 42.5, "longitude": 1.8, "hourly": {"time": []}}
    same = compare_alp([a, {**a, "generationtime_ms": 3}], "2026-12-19", 2000)
    assert same["eligible_coordinates"] == 1 and same["neither"] == 24
    conflicting = compare_alp([a, {**a, "elevation": 1000}], "2026-12-19", 2000)
    assert conflicting["conflicting_coordinates"] == 1 and conflicting["expected_node_hours"] == 0
    # Same raw samples, two distinct archived interval conventions.
    start=dt.datetime(2026,12,18,23,tzinfo=dt.timezone.utc)
    ts=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(25)]
    r={"utc_offset_seconds":0,"hourly":{"time":ts,"snowfall":[10.]+[0.]*23+[20.],"wind_gusts_10m":[100.]+[0.]*23+[200.]},"hourly_units":{"snowfall":"cm","wind_gusts_10m":"km/h"}}
    assert archived_daily(r,"2026-12-19","snowfall",1)==10.
    assert archived_daily(r,"2026-12-19","snowfall",2)==20.
    assert peak(r,"2026-12-19",1)["gust_kmh"]==100.
    assert peak(r,"2026-12-19",2)["gust_kmh"]==200.
    assert peak(r,"2026-12-19",2)["valid_end_local"]==["2026-12-20T00:00:00+01:00"]
    print("audit selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("regional-grid-evidence"))
    p.add_argument("--out",type=Path,default=Path("regional-grid-audit"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else: audit(a.source,a.out)
