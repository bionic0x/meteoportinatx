#!/usr/bin/env python3
"""Terrain shortwave projection on repository GLO-30 display tiles; experimental."""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import time
from urllib.parse import urlencode
from functools import lru_cache
from collections import Counter
import regional_grid_5d as grid
import regional_grid_slr as slr
import regional_grid_phase as phase
from geo05_grandvalira_horizon import horizon, sky_view_horizontal, AZ
from geo05_grandvalira_solar import solar_geometry

FIELDS={"snowfall":"cm","shortwave_radiation":"W/m²","direct_radiation":"W/m²","diffuse_radiation":"W/m²"}
NODES={(42.5,2.0):("est_font_romeu","est_les_angles","est_formigueres"),
       (42.5,1.5):("est_pal_arinsal",)}
ROOT=grid.ROOT/"lab/terrain/data"
R=6371000.
Z=10
UTC=dt.timezone.utc

def destination(lat,lon,bearing,d):
    p,l,a=map(math.radians,(lat,lon,bearing)); q=d/R
    pp=math.asin(math.sin(p)*math.cos(q)+math.cos(p)*math.sin(q)*math.cos(a))
    ll=l+math.atan2(math.sin(a)*math.sin(q)*math.cos(p),math.cos(q)-math.sin(p)*math.sin(pp))
    return math.degrees(pp),math.degrees(ll)

class DEM:
    def __init__(self,root):
        self.root=root;self.hashes={}
    @lru_cache(maxsize=32)
    def tile(self,x,y):
        from PIL import Image
        f=self.root/"dem"/str(Z)/str(x)/(str(y)+".png")
        if not f.is_file():return None
        self.hashes[str(f.relative_to(self.root))]=hashlib.sha256(f.read_bytes()).hexdigest()
        with Image.open(f) as im:return im.convert("RGBA")
    def sample(self,lat,lon):
        p=math.radians(lat);n=256*2**Z
        x=math.floor((lon+180)/360*n);y=math.floor((1-math.asinh(math.tan(p))/math.pi)/2*n)
        im=self.tile(x//256,y//256)
        if im is None:return None
        r,g,b,a=im.getpixel((x%256,y%256))
        return r*256+g+b/256-32768 if a==255 else None

def terrain(dem,lat,lon):
    z=dem.sample(lat,lon)
    if z is None:return None
    d=150.
    north,east,south,west=[dem.sample(*destination(lat,lon,a,d)) for a in (0,90,180,270)]
    if not all(grid.finite(v) for v in (north,east,south,west)):return None
    dy=(north-south)/(2*d);dx=(east-west)/(2*d)
    slope=math.degrees(math.atan(math.hypot(dx,dy)))
    aspect=math.degrees(math.atan2(-dx,-dy))%360
    distances=list(range(125,1001,125))+list(range(1250,10001,250))
    angles=[horizon(z,distances,[dem.sample(*destination(lat,lon,a,d)) for d in distances],10000) for a in AZ]
    svf=sky_view_horizontal(angles)
    if svf is None:return None
    return {"lat":lat,"lon":lon,"dem_z_m":z,"slope_deg":slope,"aspect_deg":aspect,"horizon_deg":angles,"sky_view_horizontal":svf}

def shaded_geometry(lat,lon,end,slope,aspect,angles):
    # Same preceding-hour solar-vector convention as GEO-05.
    phi,beta,az=map(math.radians,(lat,slope,aspect))
    hsum=tsum=ssum=0.
    for i in range(12):
        t=end-dt.timedelta(minutes=57.5-5*i)
        day=t.timetuple().tm_yday
        g=2*math.pi/365*(day-1+(t.hour+t.minute/60-12)/24)
        eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
        dec=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
        ha=math.radians((t.hour*60+t.minute+t.second/60+eq+4*lon)/4-180)
        east=-math.cos(dec)*math.sin(ha)
        north=math.cos(phi)*math.sin(dec)-math.sin(phi)*math.cos(dec)*math.cos(ha)
        up=math.sin(phi)*math.sin(dec)+math.cos(phi)*math.cos(dec)*math.cos(ha)
        if up<=0:continue
        tilt=max(0.,up*math.cos(beta)+math.sin(beta)*(north*math.cos(az)+east*math.sin(az)))
        hsum+=up;tsum+=tilt
        a=math.degrees(math.atan2(east,north))%360; j=int(a/5);w=a/5-j
        hor=(1-w)*angles[j]+w*angles[(j+1)%72]
        if math.degrees(math.asin(min(1.,up)))>hor:ssum+=tilt
    return hsum/12,tsum/12,ssum/12

def project(ghi,direct,diffuse,geo,site):
    if not all(grid.finite(v) and 0<=v<=1500 for v in (ghi,direct,diffuse)):return None
    if abs(ghi-direct-diffuse)>max(3.,.03*ghi):return None
    h,t,s=geo
    if ghi==0 and direct==0 and diffuse==0:return (0.,0.)
    if h<=0 or (direct>0 and (h<.05 or direct/h>1415)):return None
    sky=(1+math.cos(math.radians(site["slope_deg"])))/2
    # Ground-reflected flux deliberately excluded; diffuse attenuation is approximate.
    a=direct*t/h+diffuse*sky
    b=direct*s/h+diffuse*sky*site["sky_view_horizontal"]
    if not 0<=b<=a+1e-8:return None
    return a,b

def project_native(ghi,beam,diff,native_h,geo,site):
    if not all(grid.finite(v) and 0<=v<=1500 for v in (ghi,beam,diff)):
        return None,"INVALID_COMPONENT"
    if abs(ghi-beam-diff)>max(3.,.03*ghi):
        return None,"COMPONENT_CLOSURE"
    if beam>0 and native_h<=0:return None,"BEAM_AT_NATIVE_NIGHT"
    dni=beam/native_h if beam>0 else 0.
    # This is an effective daylight beam under the constant-DNI hourly assumption,
    # not a measured DNI. Do not repair a beam exceeding the physical ceiling.
    if dni>1415:return None,"BEAM_CEILING"
    _,tilt,shaded=geo
    sky=(1+math.cos(math.radians(site["slope_deg"])))/2
    # Diffuse twilight may exist when the geometric sun is below the horizon.
    a=dni*tilt+diff*sky
    b=dni*shaded+diff*sky*site["sky_view_horizontal"]
    if not 0<=b<=a+1e-8:return None,"OTHER_GEOMETRY"
    return (a,b),None

def summarize(ts,data,site,start,end,loc):
    ix={t:i for i,t in enumerate(ts)}
    dates=[start+dt.timedelta(hours=i) for i in range(1,int((end-start).total_seconds()/3600)+1)]
    if any(t.strftime("%Y-%m-%dT%H:%M") not in ix for t in dates):return {"state":"UNKNOWN","reason":"missing interval"}
    geos=[shaded_geometry(site["lat"],site["lon"],t,site["slope_deg"],site["aspect_deg"],site["horizon_deg"]) for t in dates]
    native=[solar_geometry(loc[0],loc[1],t,0.,0.)[0] for t in dates]
    rows=[];rejected=Counter()
    for mid in sorted(data["snowfall"],key=str):
        sums=[0.,0.,0.]
        for t,g,h in zip(dates,geos,native):
            i=ix[t.strftime("%Y-%m-%dT%H:%M")]
            ghi,dif,dir=(data[k][mid][i] for k in ("shortwave_radiation","diffuse_radiation","direct_radiation"))
            p,reason=project_native(ghi,dir,dif,h,g,site)
            if p is None:rejected[reason]+=1;break
            for j,v in enumerate((ghi,*p)):sums[j]+=v*.0036
        else:rows.append(sums)
    return {"state":"COMPLETE" if len(rows)==phase.N else "UNKNOWN","complete_members":len(rows),"rejected":dict(rejected),
            **{k:slr.residual.stats([r[j] for r in rows]) if len(rows)==phase.N else None for j,k in enumerate(("horizontal_mj_m2","tilted_unshaded_mj_m2","tilted_shaded_mj_m2"))},
            "paired_shade_loss_mj_m2":slr.residual.stats([r[1]-r[2] for r in rows]) if len(rows)==phase.N else None}

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    doc=json.loads((grid.ROOT/"src/pirineo_orografia.json").read_text())
    manifest=(ROOT/"manifest.json").read_bytes()
    dem=DEM(ROOT)
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=72)
    report={"experimental":True,"cycle_utc":None,"period":[start.isoformat(),end.isoformat()],"nodes":{},
            "terrain_manifest_sha256":hashlib.sha256(manifest).hexdigest(),
            "note":"GLO-30 derived z10 tiles ~112m, 5-degree rays to 10 km. Station point radiation sensitivity only; native model forcing, no local temperature/precipitation, no ground reflection or observed snow albedo. Approximate diffuse sky view; no melt calculation."}
    for (lat,lon),sites in NODES.items():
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
                point=doc["puntos"][sid];site=terrain(dem,point["lat"],point["lon"])
                r["sites"][sid]={"state":"UNKNOWN","reason":"missing terrain"} if site is None else {"terrain":site,**summarize(ts,data,site,start,end,loc)}
            r["state"]="COMPLETE" if all(v["state"]=="COMPLETE" for v in r["sites"].values()) else "PARTIAL_OR_UNKNOWN"
        except Exception as e:r["error"]=str(e)
        r["retrieved_utc"]=dt.datetime.now(UTC).isoformat();time.sleep(2)
    report["terrain_tile_sha256"]=dem.hashes
    grid.write_json(out/"manifest.json",report)
    compact={k:{a:b for a,b in r.items() if a not in ("attempts","url")} for k,r in report["nodes"].items()}
    for r in compact.values():
        for s in r["sites"].values():
            if "terrain" in s:s["terrain"]={k:v for k,v in s["terrain"].items() if k!="horizon_deg"}
    print(json.dumps({"period":report["period"],"tiles":len(dem.hashes),"nodes":compact},ensure_ascii=False,allow_nan=False))
    return any(r.get("file") for r in report["nodes"].values())

def selftest():
    end=dt.datetime(2026,12,21,12,tzinfo=UTC)
    a=shaded_geometry(42.5,2.,end,25,180,[0]*72)
    b=solar_geometry(42.5,2.,end,25,180)
    assert all(abs(x-y)<1e-10 for x,y in zip(a,b))
    assert abs(a[1]-a[2])<1e-10
    c=shaded_geometry(42.5,2.,end,25,180,[90]*72)
    assert c[2]==0
    assert project(100,50,50,(.5,.5,.5),{"slope_deg":0,"sky_view_horizontal":1})==(100.,100.)
    assert project(100,50,50,(.5,.5,0),{"slope_deg":0,"sky_view_horizontal":.5})==(100.,25.)
    assert project(100,0,0,(.5,.5,.5),{"slope_deg":0,"sky_view_horizontal":1}) is None
    print("terrain shortwave selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-terrain-solar"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if main(a.out) else 2)
