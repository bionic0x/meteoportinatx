#!/usr/bin/env python3
"""Frozen wind replay: retained mobile dry snow tracer, closed equal-area patches."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase
import regional_grid_wind as wind
import regional_grid_terrain_solar as solar
from alp_snowpack import advance
from alp_microclimate import dew
from weather_core import wet_bulb_psychro

PARAMS={"mobile_tau_h":24.,"initial_mobile_mm":[0.,5.],
        "old_max_fraction_per_hour":.15,"dry_liquid_limit_mm":1e-8}
# An illustrative tracer sensitivity, not a measured erosion law.

def mobilize(states,mobile,t,speed,direction,sites,enabled=True):
    """Simultaneous one-hop dry solid transfers with bulk-volume conservation."""
    n=len(states)
    if len(mobile)!=n or len(sites)!=n:raise ValueError("shape mismatch")
    if any(not all(grid.finite(v) for v in (*s,m)) or min(*s,m)<0 or m>s[0]+1e-8
           for s,m in zip(states,mobile)):raise ValueError("invalid mobile inventory")
    if not enabled or t>wind.PARAMS["max_temperature_c"] or speed<=wind.PARAMS["threshold_ms"]:
        return list(states),list(mobile),[0.]*n,0.
    frac=PARAMS["old_max_fraction_per_hour"]*min(1.,(speed-wind.PARAMS["threshold_ms"])/(wind.PARAMS["full_transport_ms"]-wind.PARAMS["threshold_ms"]))
    sector=int((direction+22.5)%360//45)
    a=math.radians(sector*45+180);dx,dy=round(math.sin(a)),round(math.cos(a))
    lookup={(p["x"],p["y"]):i for i,p in enumerate(sites)}
    ice=[0.]*n;vol=[0.]*n;moved=0.
    for i,p in enumerate(sites):
        j=lookup.get((p["x"]+dx,p["y"]+dy))
        if j is None or states[i][1]>PARAMS["dry_liquid_limit_mm"]:continue
        contrast=sites[j]["sx_deg"][sector]-p["sx_deg"][sector]
        if contrast<=0 or states[i][0]<=0:continue
        amount=min(mobile[i],states[i][0])*frac*min(1.,contrast/15.)
        volume=states[i][2]*amount/states[i][0]
        ice[i]-=amount;ice[j]+=amount;vol[i]-=volume;vol[j]+=volume;moved+=amount
    nxt=[(s[0]+ice[i],s[1],s[2]+vol[i]) for i,s in enumerate(states)]
    pool=[m+ice[i] for i,m in enumerate(mobile)]
    if any(min(*s,m)<-1e-9 or m>s[0]+1e-8 for s,m in zip(nxt,pool)):
        raise ArithmeticError("negative inventory")
    if abs(sum(ice))>1e-8 or abs(sum(vol))>1e-10:raise ArithmeticError("transport conservation")
    return nxt,pool,ice,moved

def run_member(ts,data,mid,loc,sites,start,end,initial_mobile,enabled=True):
    ix={t:i for i,t in enumerate(ts)}
    dates=[start+dt.timedelta(hours=i) for i in range(1,int((end-start).total_seconds()/3600)+1)]
    if not dates or any(t.strftime("%Y-%m-%dT%H:%M") not in ix for t in dates):return None,"MISSING_INTERVAL"
    n=len(sites);states=[(30.,0.,.1) for _ in sites];pool=[initial_mobile]*n
    oldnet=[0.]*n;freshnet=[0.]*n;runoff=[0.]*n
    native=old_moved=fresh_moved=peak=0.;active=0;history=[]
    for stamp in dates:
        i=ix[stamp.strftime("%Y-%m-%dT%H:%M")]
        t,rh,p,pr,swe,snow,w,d,rad=(data[k][mid][i] for k in ("temperature_2m","relative_humidity_2m","surface_pressure","precipitation",slr.SWE,"snowfall","wind_speed_10m","wind_direction_10m","shortwave_radiation"))
        if not all(grid.finite(v) for v in (t,rh,p,pr,swe,snow,w,d,rad)) or min(pr,swe,snow,w,rad)<0 or not -100<t<60 or not 0<rh<=100 or not 500<p<=1100 or not 0<=d<=360 or rad>1500 or w>300:return None,"INVALID_FORCING"
        if swe>pr+.15 or abs(snow-.7*swe)>.15:return None,"MASS_CONFLICT"
        ratio=slr.ratio(data,mid,i,loc[2]) if swe>0 else 10
        if not grid.finite(ratio) or not 4<=ratio<=25:return None,"SLR_INVALID"
        td=dew(t,rh);tw=wet_bulb_psychro(t,td,p) if td is not None else None
        if not grid.finite(tw):return None,"WET_BULB_INVALID"
        total=max(pr,swe);rain=total-swe;native+=total
        # Older tracer is transferred before current snowfall; no same-hour retransfer.
        states,pool,net,moved=mobilize(states,pool,t,w/3.6,d,sites,enabled)
        old_moved+=moved;active+=int(moved>0)
        additions,moved_fresh=wind.transfer(swe,t,w/3.6,d,sites)
        fresh_moved+=moved_fresh
        for j,a in enumerate(additions):
            oldnet[j]+=net[j];freshnet[j]+=a-swe
            states[j],f=advance(states[j],t,tw,rain+a,rad*.0036,natural_swe_mm=a,fresh_density_kg_m3=1000/ratio,radiation_transmission=1.)
            runoff[j]+=f["runoff_mm"]
            # Aging changes tracer eligibility, not physical mass. Melt removes mobile ice
            # conservatively first; wet/warm snow is not available for next-hour erosion.
            mobile=max(0.,pool[j]+a-f["melt_mm"])
            pool[j]=min(states[j][0],mobile*math.exp(-1/PARAMS["mobile_tau_h"])) if t<=wind.PARAMS["max_temperature_c"] and states[j][1]<=PARAMS["dry_liquid_limit_mm"] else 0.
        residual=n*(30+native)-sum(sum(s[:2]) for s in states)-sum(runoff)
        peak=max(peak,abs(residual))
        if abs(residual)>1e-7 or abs(sum(oldnet))>1e-7 or abs(sum(freshnet))>1e-7:raise ArithmeticError("period mass balance")
        history.append({"utc":stamp.isoformat(),"mobile_swe_mm":list(pool),"depth_cm":[s[2]*100 for s in states],"old_transfer_mm_sum":moved})
    return {"old_moved_mm_sum":old_moved,"fresh_moved_mm_sum":fresh_moved,"old_active_hours":active,"max_mass_residual_mm":peak,
            "patches":[{"id":s["id"],"old_net_mm":oldnet[j],"fresh_net_mm":freshnet[j],"final_swe_mm":sum(states[j][:2]),"final_depth_cm":states[j][2]*100} for j,s in enumerate(sites)],"hourly":history},None

def compare(ts,data,loc,sites,start,end):
    scenarios={str(x):[] for x in PARAMS["initial_mobile_mm"]};bad=Counter()
    for mid in sorted(data["snowfall"],key=str):
        base,err=run_member(ts,data,mid,loc,sites,start,end,0.,enabled=False)
        if base is None:bad[err]+=1;continue
        original,err=wind.run_member(ts,data,mid,loc,sites,start,end)
        if original is None:raise ArithmeticError("legacy member mismatch")
        if any(abs(a["final_depth_cm"]-b["final_depth_cm"])>1e-8 or abs(a["final_swe_mm"]-b["final_swe_mm"])>1e-8 for a,b in zip(base["patches"],original["patches"])):raise ArithmeticError("baseline changed")
        for initial in PARAMS["initial_mobile_mm"]:
            row,reason=run_member(ts,data,mid,loc,sites,start,end,initial)
            if row is None:raise ArithmeticError("paired scenario missing "+str(reason))
            for a,b in zip(row["patches"],base["patches"]):
                a["depth_delta_cm"]=a["final_depth_cm"]-b["final_depth_cm"]
                a["swe_delta_mm"]=a["final_swe_mm"]-b["final_swe_mm"]
            scenarios[str(initial)].append({"member":str(mid),**row})
    out={"complete_members":len(next(iter(scenarios.values()))),"rejections":dict(bad),"scenarios":{}}
    for key,rows in scenarios.items():
        result={"members":rows}
        if len(rows)==phase.N:
            result.update({k:slr.residual.stats([m[k] for m in rows]) for k in ("old_moved_mm_sum","fresh_moved_mm_sum","old_active_hours")})
            result["max_mass_residual_mm"]=max(r["max_mass_residual_mm"] for r in rows)
            result["patches"]=[{"id":s["id"],**{k:slr.residual.stats([r["patches"][j][k] for r in rows]) for k in ("old_net_mm","depth_delta_cm","swe_delta_mm")}} for j,s in enumerate(sites)]
        out["scenarios"][key]=result
    return out

def replay(src,out):
    raw_m=(src/"manifest.json").read_bytes();m=json.loads(raw_m)
    if m.get("schema")!="regional-wind-sensitivity/1":raise ValueError("unexpected schema")
    start,end=map(dt.datetime.fromisoformat,m["period"])
    for path,sha in m["terrain_tile_sha256"].items():
        if hashlib.sha256((solar.ROOT/path).read_bytes()).hexdigest()!=sha:raise ValueError("terrain digest mismatch")
    report={"experimental":True,"calibrated":False,"source_manifest_sha256":hashlib.sha256(raw_m).hexdigest(),
        "period":m["period"],"parameters":PARAMS,"nodes":{},
        "note":"Closed equal-area patch sensitivity. Older mobile dry snow tracer: 24-hour exponential decay, zero on warm/wet snow, 0/5 mm initially mobile within 30 mm initial SWE. No new mass created. Bulk donor volume transferred; no wind packing, sublimation or export. Native wind/thermodynamics, not measured local drift."}
    for key,r in m["nodes"].items():
        if r.get("state")!="COMPLETE":continue
        raw=(src/Path(r["file"]).name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("forcing digest mismatch")
        row=json.loads(raw);loc=[row.get(k) for k in ("latitude","longitude","elevation")]
        if loc!=r["location"]:raise ValueError("location mismatch")
        ts,data=slr.parse(row,wind.FIELDS)
        sites=[{k:p[k] for k in ("id","x","y","lat","lon","dem_z_m","sx_deg")} for p in r["patches"]]
        report["nodes"][key]={"station_reference":r["station_reference"],"location":loc,**compare(ts,data,loc,sites,start,end)}
    out.mkdir(parents=True,exist_ok=True)
    grid.write_json(out/"manifest.json",report)
    compact={k:{**{a:b for a,b in r.items() if a!="scenarios"},"scenarios":{s:{a:b for a,b in v.items() if a!="members"} for s,v in r["scenarios"].items()}} for k,r in report["nodes"].items()}
    print(json.dumps({"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r["complete_members"]==phase.N for r in report["nodes"].values())

def selftest():
    sites=[{"x":0,"y":0,"sx_deg":[0]*8},{"x":0,"y":-1,"sx_deg":[15]*8}]
    states=[(30.,0.,.1)]*2
    a,p,net,m=mobilize(states,[5.,0.],-5,20,0,sites)
    assert abs(m-.75)<1e-10 and abs(sum(net))<1e-10
    assert abs(sum(s[0] for s in a)-60)<1e-10 and abs(sum(s[2] for s in a)-.2)<1e-10
    assert mobilize(states,[5.,0.],2,20,0,sites)[-1]==0
    assert mobilize([(30.,1.,.1),states[1]],[5.,0.],-5,20,0,sites)[-1]==0
    assert mobilize(states,[5.,0.],-5,20,0,sites,False)[-1]==0
    print("mobile snow tracer selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("wind"))
    p.add_argument("--out",type=Path,default=Path("regional-mobile-snow"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
