#!/usr/bin/env python3
"""Replay archived maps with correct preceding-hour intervals, and verify ensemble totals."""
import argparse
import datetime as dt
import json
from pathlib import Path
import regional_grid_5d as grid
import regional_grid_audit as audit
import regional_grid_ensemble as ens

def corrected(r,day,key):
    if not r: return None
    h=r.get("hourly",{})
    if r.get("hourly_units",{}).get(key)!=grid.SPECS[key][1]: return None
    start=dt.datetime.fromisoformat(day).replace(tzinfo=grid.ZONE).astimezone(dt.timezone.utc)
    shift=0 if key=="freezing_level_height" else 1
    expected=[(start+dt.timedelta(hours=i+shift)).strftime("%Y-%m-%dT%H:%M") for i in range(grid.expected_hours(day))]
    ts=h.get("time",[])
    if len(ts)!=len(set(ts)): return None
    ix={t:i for i,t in enumerate(ts)}
    if any(t not in ix for t in expected): return None
    a=h.get(key,[])
    ids=[ix[t] for t in expected]
    if any(i>=len(a) or not grid.finite(a[i]) or a[i]<0 for i in ids): return None
    v=[a[i] for i in ids]
    return max(v) if key=="wind_gusts_10m" else sum(v)/len(v) if key=="freezing_level_height" else sum(v)

def deterministic(src,out):
    m=json.loads((src/"manifest.json").read_text())
    if m["points"]!=[list(p) for p in grid.POINTS]: raise ValueError("grid mismatch")
    groups,n=audit.restore(src,m)
    report={"original_manifest_sha256":audit.digest((src/"manifest.json").read_bytes()),
            "verified_receipts":n,"production_daily_comparisons":0,"production_daily_mismatches":0,"semantics":"snowfall/precipitation/previous-hour gust use (local midnight,next midnight]; instantaneous isocero uses [start,end)","models":{}}
    for model,meta in m["models"].items():
        rows=groups.get((model,"surface"),[None]*len(grid.POINTS))
        days={}
        for day,fields in meta["daily"].items():
            days[day]={}
            for key,entry in fields.items():
                values=[corrected(r,day,key) for r in rows]
                live=[grid.daily(r,day,key) for r in rows]
                report["production_daily_comparisons"]+=len(rows)
                report["production_daily_mismatches"]+=sum(a!=b for a,b in zip(values,live))
                if live!=values: raise ValueError(f"capture/replay interval mismatch: {model} {day} {key}")
                old=entry["values"]
                valid=[v for v in values if grid.finite(v)]
                delta=[v-o for v,o in zip(values,old) if grid.finite(v) and grid.finite(o)]
                days[day][key]={"valid":len(valid),"previous_valid":entry["valid"],
                    "changed_common":sum(abs(d)>1e-8 for d in delta),
                    "max_abs_delta":max(map(abs,delta)) if delta else None,
                    "max":max(valid) if valid else None,"values":values}
                if valid: grid.map_svg(out,model,day,key,values)
        report["models"][model]=days
    return report

def ensemble(src):
    m=json.loads((src/"manifest.json").read_text())
    if m["points"]!=[list(p) for p in grid.POINTS]: raise ValueError("ensemble grid mismatch")
    periods={k:tuple(dt.datetime.fromisoformat(t) for t in p) for k,p in m["periods"].items()}
    report={"manifest_sha256":audit.digest((src/"manifest.json").read_bytes()),"verified_receipts":0,"models":{}}
    doc=json.loads((grid.ROOT/"src/pirineo_orografia.json").read_text())
    stations=("est_masella","est_la_molina","est_gv_pas","est_gv_soldeu","est_arcalis","est_pal_arinsal",
              "est_font_romeu","est_les_angles","est_formigueres","est_porte")
    for model,info in m["models"].items():
        n=info["expected_members"]
        if n!=ens.MODELS[model][0]: raise ValueError("roster mismatch")
        restored={k:[None]*len(grid.POINTS) for k in periods}
        for rec in m["receipts"]:
            if rec["model"]!=model or "file" not in rec: continue
            if Path(rec["file"]).name!=rec["file"]: raise ValueError("bad path")
            raw=(src/rec["file"]).read_bytes()
            if audit.digest(raw)!=rec["sha256"]: raise ValueError("hash mismatch")
            report["verified_receipts"]+=1
            if rec["status"]!="OK": continue
            for j,r in enumerate(json.loads(raw)):
                try: ts,mem=ens.member_series(r,model,n)
                except (ValueError,TypeError,KeyError): continue
                loc=[r.get(k) for k in ("latitude","longitude","elevation")]
                if not all(grid.finite(v) for v in loc): continue
                i=rec["start"]+j
                if loc!=info["locations"][i]: raise ValueError("location mismatch")
                for k,(a,b) in periods.items():
                    restored[k][i]=ens.summarize(ts,mem,a,b)
        if restored!=info["results"]: raise ValueError("ensemble replay mismatch")
        result={"coverage":info["coverage"],"periods":{}}
        for k in ("total72h","total120h"):
            vals=restored[k]
            all_valid=[v for v in vals if v]
            prox={}
            for s in stations:
                pt=doc["puntos"][s]; loc=(pt["lat"],pt["lon"])
                candidates=[(audit.distance_km(loc,l[:2]),i,l) for i,l in enumerate(info["locations"]) if l]
                if not candidates: prox[s]=None;continue
                d,i,l=min(candidates)
                v=vals[i]
                prox[s]={"distance_km":round(d,2),"elevation_m":l[2],
                    "stats":{a:b for a,b in v.items() if a!="member_totals_cm"} if v and d<=15 else None}
            result["periods"][k]={"p50_domain_range":[min(v["p50"] for v in all_valid),max(v["p50"] for v in all_valid)] if all_valid else None,
                "station_proxies":prox}
        report["models"][model]=result
    return report

def selftest():
    day="2026-12-19"
    ts=["2026-12-18T23:00"]+[f"{day}T{h:02}:00" for h in range(24)]
    r={"utc_offset_seconds":0,"hourly_units":{"snowfall":"cm","wind_gusts_10m":"km/h","freezing_level_height":"m"},
       "hourly":{"time":ts,"snowfall":[100]+[1]*24,"wind_gusts_10m":[100]+[1]*23+[50],"freezing_level_height":[1000]*25}}
    assert corrected(r,day,"snowfall")==24
    assert corrected(r,day,"wind_gusts_10m")==50
    assert corrected(r,day,"freezing_level_height")==1000
    assert corrected(r,"2026-12-20","snowfall") is None
    for key in ("snowfall","wind_gusts_10m","freezing_level_height"):
        assert corrected(r,day,key)==grid.daily(r,day,key)
    print("interval selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--det",type=Path,default=Path("det"))
    p.add_argument("--ens",type=Path,default=Path("ens"))
    p.add_argument("--out",type=Path,default=Path("regional-replay"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest()
    else:
        a.out.mkdir(parents=True,exist_ok=True)
        d=deterministic(a.det,a.out)
        e=ensemble(a.ens)
        grid.write_json(a.out/"audit.json",{"deterministic":d,"ensemble":e})
        for days in d["models"].values():
            for fields in days.values():
                for v in fields.values(): v.pop("values")
        print(json.dumps({"deterministic":d,"ensemble":e},allow_nan=False))
