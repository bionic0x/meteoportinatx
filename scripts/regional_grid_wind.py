#!/usr/bin/env python3
"""Closed equal-area patch fresh-snow redistribution sensitivity, not a drift forecast."""
import argparse
import datetime as dt
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode
import time
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase
import regional_grid_shortwave as sw
import regional_grid_terrain_solar as solar
import regional_grid_snowpack as pack
from alp_snowpack import advance
from alp_microclimate import dew
from weather_core import wet_bulb_psychro

FIELDS={**sw.FIELDS,"wind_speed_10m":"km/h","wind_direction_10m":"°"}
NODES={(42.5,2.0):"est_font_romeu",(42.5,1.5):"est_pal_arinsal"}
UTC=dt.timezone.utc
PARAMS={"threshold_ms":7.,"full_transport_ms":15.,"max_fraction":.4,
        "max_temperature_c":-1.,"patch_spacing_m":250.,"sx_radius_m":1000.}
# Hypotheses, not calibrated snow transport coefficients.

def patches(dem,lat,lon):
    out=[]
    for y in (-1,0,1):
        for x in (-1,0,1):
            d=PARAMS["patch_spacing_m"]*math.hypot(x,y)
            p=solar.destination(lat,lon,math.degrees(math.atan2(x,y))%360,d) if d else (lat,lon)
            z=dem.sample(*p)
            if not grid.finite(z):return None
            sx=[]
            for a in range(0,360,45):
                vals=[]
                for r in range(125,1001,125):
                    h=dem.sample(*solar.destination(*p,a,r))
                    if not grid.finite(h):return None
                    vals.append(math.degrees(math.atan2(h-z,r)))
                sx.append(max(vals))
            out.append({"id":f"{x},{y}","x":x,"y":y,"lat":p[0],"lon":p[1],"dem_z_m":z,"sx_deg":sx})
    return out

def transfer(swe,t,speed,direction,sites,params=PARAMS):
    if not all(grid.finite(v) for v in (swe,t,speed,direction)) or swe<0 or speed<0 or not 0<=direction<=360:
        raise ValueError("invalid forcing")
    result=[swe]*len(sites)
    moved=0.
    if t>params["max_temperature_c"] or speed<=params["threshold_ms"] or swe==0:return result,moved
    fraction=params["max_fraction"]*min(1.,(speed-params["threshold_ms"])/(params["full_transport_ms"]-params["threshold_ms"]))
    # Wind-from direction; flow destination is opposite.
    sector=int((direction+22.5)%360//45)
    a=math.radians(sector*45+180)
    dx,dy=round(math.sin(a)),round(math.cos(a))
    lookup={(p["x"],p["y"]):i for i,p in enumerate(sites)}
    for i,p in enumerate(sites):
        j=lookup.get((p["x"]+dx,p["y"]+dy))
        if j is None:continue # closed boundary, explicitly no export
        # Only redistribute toward more sheltered patch according to signed upwind horizon.
        contrast=sites[j]["sx_deg"][sector]-p["sx_deg"][sector]
        if contrast<=0:continue
        amount=swe*fraction*min(1.,contrast/15.)
        result[i]-=amount;result[j]+=amount;moved+=amount
    if min(result)<-1e-10 or abs(sum(result)-swe*len(sites))>1e-8:
        raise ArithmeticError("fresh snow mass balance")
    return result,moved

def run_member(ts,data,mid,loc,sites,start,end):
    ix={t:i for i,t in enumerate(ts)}
    dates=[start+dt.timedelta(hours=i) for i in range(1,int((end-start).total_seconds()/3600)+1)]
    if not dates or any(t.strftime("%Y-%m-%dT%H:%M") not in ix for t in dates):return None,"MISSING_INTERVAL"
    n=len(sites);states=[(30.,0.,.1) for _ in sites];base=(30.,0.,.1)
    cumulative=[0.]*n;runoff=[0.]*n;base_runoff=0.;native=0.;moved_total=0.;active=0;peak=0.;history=[]
    for stamp in dates:
        i=ix[stamp.strftime("%Y-%m-%dT%H:%M")]
        t,rh,p,pr,swe,snow,wind,direction,rad=(data[k][mid][i] for k in ("temperature_2m","relative_humidity_2m","surface_pressure","precipitation",slr.SWE,"snowfall","wind_speed_10m","wind_direction_10m","shortwave_radiation"))
        if not all(grid.finite(v) for v in (t,rh,p,pr,swe,snow,wind,direction,rad)) or min(pr,swe,snow,wind,rad)<0 or not -100<t<60 or not 0<rh<=100 or not 500<p<=1100 or not 0<=direction<=360 or rad>1500 or wind>300:
            return None,"INVALID_FORCING"
        if swe>pr+.15 or abs(snow-.7*swe)>.15:return None,"MASS_CONFLICT"
        ratio=slr.ratio(data,mid,i,loc[2]) if swe>0 else 10
        if not grid.finite(ratio) or not 4<=ratio<=25:return None,"SLR_INVALID"
        td=dew(t,rh);tw=wet_bulb_psychro(t,td,p) if td is not None else None
        if not grid.finite(tw):return None,"WET_BULB_INVALID"
        # Preserve provider native solid mass, explicitly adjust tiny rounding discrepancy.
        total=max(pr,swe);rain=total-swe;native+=total
        additions,moved=transfer(swe,t,wind/3.6,direction,sites)
        moved_total+=moved;active+=int(moved>0)
        base,f=advance(base,t,tw,total,rad*.0036,natural_swe_mm=swe,fresh_density_kg_m3=1000/ratio,radiation_transmission=1.)
        base_runoff+=f["runoff_mm"]
        for j,a in enumerate(additions):
            cumulative[j]+=a-swe
            states[j],f=advance(states[j],t,tw,rain+a,rad*.0036,natural_swe_mm=a,fresh_density_kg_m3=1000/ratio,radiation_transmission=1.)
            runoff[j]+=f["runoff_mm"]
        residual=n*(30+native)-sum(sum(s[:2]) for s in states)-sum(runoff)
        peak=max(peak,abs(residual))
        if abs(residual)>1e-7 or abs(sum(cumulative))>1e-7 or abs(30+native-sum(base[:2])-base_runoff)>1e-7:raise ArithmeticError("period mass balance")
        history.append({"utc":stamp.isoformat(),"depth_cm":[s[2]*100 for s in states],"swe_mm":[sum(s[:2]) for s in states],"baseline_depth_cm":base[2]*100,"transfer_mm_sum":moved})
    return {"moved_mm_sum":moved_total,"active_hours":active,"max_mass_residual_mm":peak,
            "patches":[{"id":s["id"],"fresh_swe_delta_mm":cumulative[j],"final_swe_mm":sum(states[j][:2]),"final_depth_cm":states[j][2]*100,
                        "depth_delta_cm":100*(states[j][2]-base[2])} for j,s in enumerate(sites)],"hourly":history},None

def summarize(ts,data,loc,sites,start,end):
    members=[];bad=Counter()
    for mid in sorted(data["snowfall"],key=str):
        row,reason=run_member(ts,data,mid,loc,sites,start,end)
        if row is None:bad[reason]+=1
        else:members.append({"id":str(mid),**row})
    result={"complete_members":len(members),"rejections":dict(bad),"members":members,"patches":[]}
    if len(members)!=phase.N:return result
    for j,s in enumerate(sites):
        result["patches"].append({**s,**{k:slr.residual.stats([m["patches"][j][k] for m in members]) for k in ("fresh_swe_delta_mm","final_swe_mm","final_depth_cm","depth_delta_cm")}})
    result.update(moved_mm_sum=slr.residual.stats([m["moved_mm_sum"] for m in members]),
                  active_hours=slr.residual.stats([m["active_hours"] for m in members]),
                  max_abs_mass_residual_mm=max(m["max_mass_residual_mm"] for m in members))
    return result

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    doc=json.loads((grid.ROOT/"src/pirineo_orografia.json").read_text())
    dem=solar.DEM(solar.ROOT)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"schema":"regional-wind-sensitivity/1","experimental":True,"calibrated":False,"cycle_utc":None,
            "period":[start.isoformat(),end.isoformat()],"parameters":PARAMS,"nodes":{},
            "note":"Equal horizontal area 3x3 closed patch scenario, fresh solid precipitation only. Native thermodynamics and horizontal radiation uniform; signed upwind DSM ray contrast selects adjacent sheltered recipient. No older snow erosion, sublimation, boundary export, local wind observations or calibrated transport. Not avalanche or piste safety assessment."}
    for (lat,lon),sid in NODES.items():
        key=f"{lat},{lon}";r={"state":"UNKNOWN","station_reference":sid,"requested_utc":dt.datetime.now(UTC).isoformat()}
        report["nodes"][key]=r
        q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest","models":slr.MODEL,
            "hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":5,"wind_speed_unit":"kmh"})
        url="https://ensemble-api.open-meteo.com/v1/ensemble?"+q;r["url"]=url
        try:
            raw=grid.read_with_retry(url,r)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/f"{lat}-{lon}.json";f.write_bytes(raw)
            r.update(file=f.name,sha256=hashlib.sha256(raw).hexdigest())
            payload=json.loads(raw);loc=[payload.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or abs(lat-loc[0])>1e-4 or abs(lon-loc[1])>1e-4:raise ValueError("native node mismatch")
            r["location"]=loc;r["variables"]={k:phase.inspect_var(payload,k,u) for k,u in FIELDS.items()}
            ts,data=slr.parse(payload,FIELDS)
            point=doc["puntos"][sid];sites=patches(dem,point["lat"],point["lon"])
            if sites is None:raise ValueError("incomplete terrain")
            r.update(summarize(ts,data,loc,sites,start,end))
            if r["complete_members"]==phase.N:r["state"]="COMPLETE"
        except Exception as e:r["error"]=str(e)
        r["retrieved_utc"]=dt.datetime.now(UTC).isoformat();time.sleep(2)
    report["terrain_tile_sha256"]=dem.hashes
    grid.write_json(out/"manifest.json",report)
    compact={k:{a:b for a,b in r.items() if a not in ("attempts","url","variables","members")} for k,r in report["nodes"].items()}
    print(json.dumps({"period":report["period"],"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r["state"]=="COMPLETE" for r in report["nodes"].values())

def selftest():
    sites=[{"x":0,"y":0,"sx_deg":[0]*8},{"x":0,"y":-1,"sx_deg":[15]*8}]
    assert transfer(10,-5,0,0,sites)==([10,10],0.)
    assert transfer(10,2,20,0,sites)==([10,10],0.)
    assert transfer(10,-5,20,0,sites)==([6.,14.],4.)
    assert transfer(10,-5,20,180,sites)==([10,10],0.)
    assert transfer(0,-5,20,0,sites)==([0,0],0.)
    print("wind redistribution selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-wind-evidence"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
