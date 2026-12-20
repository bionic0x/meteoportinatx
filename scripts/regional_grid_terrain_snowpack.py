#!/usr/bin/env python3
"""Same-response ensemble snowpack sensitivity to terrain-projected shortwave."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from collections import Counter
import time
from urllib.parse import urlencode
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase
import regional_grid_shortwave as sw
import regional_grid_terrain_solar as solar
import regional_grid_snowpack as pack

FIELDS={**sw.FIELDS,**solar.FIELDS}
UTC=dt.timezone.utc
MODES=("horizontal","tilted","shaded")

def projected(ts,data,loc,site,start,end):
    ix={t:i for i,t in enumerate(ts)}
    dates=[start+dt.timedelta(hours=i) for i in range(1,int((end-start).total_seconds()/3600)+1)]
    if not dates or any(t.strftime("%Y-%m-%dT%H:%M") not in ix for t in dates):
        raise ValueError("missing interval")
    geos=[solar.shaded_geometry(site["lat"],site["lon"],t,site["slope_deg"],site["aspect_deg"],site["horizon_deg"]) for t in dates]
    native=[solar.solar_geometry(loc[0],loc[1],t,0.,0.)[0] for t in dates]
    arrays={mode:{} for mode in MODES}
    rejects=Counter()
    for mid in sorted(data["snowfall"],key=str):
        for mode in MODES:arrays[mode][mid]=[None]*len(ts)
        for t,g,h in zip(dates,geos,native):
            i=ix[t.strftime("%Y-%m-%dT%H:%M")]
            ghi,beam,diff=(data[k][mid][i] for k in ("shortwave_radiation","direct_radiation","diffuse_radiation"))
            p,reason=solar.project_native(ghi,beam,diff,h,g,site)
            if p is None:
                rejects[reason]+=1;continue
            for mode,v in zip(MODES,(ghi,*p)):arrays[mode][mid][i]=v
    return arrays,dict(rejects)

def evaluate(ts,data,loc,site,start,end):
    rad,rejections=projected(ts,data,loc,site,start,end)
    bymode={mode:{**data,"shortwave_radiation":rad[mode]} for mode in MODES}
    modes={mode:pack.summarize(ts,d,loc,start,end,radiation=True) for mode,d in bymode.items()}
    result={"state":"UNKNOWN","projection_rejections":rejections,"modes":modes,"paired_deltas":{}}
    if not all(x["complete_members"]==phase.N for x in modes.values()):return result
    # Compare identical members, not differences between independent quantiles.
    delta={}
    for mid in sorted(data["snowfall"],key=str):
        runs={}
        for mode,d in bymode.items():
            value,reason=pack.run_member(ts,d,mid,loc,start,end,radiation=True)
            if value is None:raise ArithmeticError("paired member unexpectedly missing: "+str(reason))
            runs[mode]=value["series"]
        for scenario in runs["horizontal"]:
            label="/".join(scenario)
            for a,b in (("tilted","horizontal"),("shaded","tilted"),("shaded","horizontal")):
                k=label+"/"+a+"_minus_"+b
                x,y=runs[a][scenario],runs[b][scenario]
                row=delta.setdefault(k,{"depth_cm":[],"swe_mm":[],"melt_mm":[],"runoff_mm":[]})
                for field in ("depth_cm","swe_mm"):row[field].append(x[-1][field]-y[-1][field])
                for field in ("melt_mm","runoff_mm"):row[field].append(sum(z[field] for z in x)-sum(z[field] for z in y))
    result["paired_deltas"]={k:{f:slr.residual.stats(v) for f,v in x.items()} for k,x in delta.items()}
    result["state"]="COMPLETE"
    return result

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    doc=json.loads((grid.ROOT/"src/pirineo_orografia.json").read_text())
    dem=solar.DEM(solar.ROOT)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"schema":"regional-terrain-snowpack/1","experimental":True,"calibrated":False,"cycle_utc":None,
        "period":[start.isoformat(),end.isoformat()],"nodes":{},
        "terrain_manifest_sha256":hashlib.sha256((solar.ROOT/"manifest.json").read_bytes()).hexdigest(),
        "note":"Only shortwave is changed by terrain. Native model temperature, humidity, pressure and precipitation are unchanged; site elevation is not the thermal forcing altitude. Hypothetical initial snow states, no actual depth or piste forecast. Degree-hour plus absorbed shortwave is an uncalibrated additive sensitivity; no longwave, terrain reflection or wind transport."}
    for (lat,lon),sites in solar.NODES.items():
        key=f"{lat},{lon}";r={"state":"UNKNOWN","requested_utc":dt.datetime.now(UTC).isoformat(),"sites":{}}
        report["nodes"][key]=r
        q=urlencode({"latitude":lat,"longitude":lon,"elevation":"nan","cell_selection":"nearest","models":slr.MODEL,
            "hourly":",".join(FIELDS),"timezone":"GMT","forecast_days":5})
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
            for sid in sites:
                point=doc["puntos"][sid];site=solar.terrain(dem,point["lat"],point["lon"])
                r["sites"][sid]={"state":"UNKNOWN","reason":"missing terrain"} if site is None else {"terrain":site,**evaluate(ts,data,loc,site,start,end)}
            r["state"]="COMPLETE" if r["sites"] and all(v["state"]=="COMPLETE" for v in r["sites"].values()) else "PARTIAL_OR_UNKNOWN"
        except Exception as e:r["error"]=str(e)
        r["retrieved_utc"]=dt.datetime.now(UTC).isoformat();time.sleep(2)
    report["terrain_tile_sha256"]=dem.hashes
    grid.write_json(out/"manifest.json",report)
    compact={}
    for k,r in report["nodes"].items():
        v={a:b for a,b in r.items() if a not in ("attempts","url","sites","variables")}
        v["sites"]={}
        for sid,s in r["sites"].items():
            row={a:b for a,b in s.items() if a not in ("terrain","modes","paired_deltas")}
            if "terrain" in s:row["terrain"]={a:b for a,b in s["terrain"].items() if a!="horizon_deg"}
            if "modes" in s:row["modes"]={a:{"complete_members":b["complete_members"],"rejections":b["rejections"],
                "shortwave_mj_m2":b.get("shortwave_mj_m2"),"initial30_kuchera":b["scenarios"].get("initial30/kuchera",{}).get("final")} for a,b in s["modes"].items()}
            row["paired_deltas"]={a:b for a,b in s.get("paired_deltas",{}).items() if a.startswith("initial30/kuchera/")}
            v["sites"][sid]=row
        compact[k]=v
    print(json.dumps({"period":report["period"],"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(s["state"]=="COMPLETE" for r in report["nodes"].values() for s in r["sites"].values())

def selftest():
    from alp_snowpack import advance
    solar.selftest()
    site={"slope_deg":0,"sky_view_horizontal":.5}
    p,err=solar.project_native(100,50,50,.5,(.5,.5,0),site)
    assert err is None and p==(100.,25.)
    a,f=advance((30.,0.,.1),2,1,0,p[0]*.0036,radiation_transmission=1.)
    b,g=advance((30.,0.,.1),2,1,0,p[1]*.0036,radiation_transmission=1.)
    assert f["melt_mm"]>g["melt_mm"]
    assert abs(sum(a[:2])+f["runoff_mm"]-30)<1e-8
    assert abs(sum(b[:2])+g["runoff_mm"]-30)<1e-8
    print("terrain snowpack selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-terrain-snowpack"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
