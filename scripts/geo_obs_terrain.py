#!/usr/bin/env python3
"""FSC illumination diagnostic at native pixel centres, independently of FSC flags."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import os

from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, ROLES, canonical, sha, now
from geo_obs_e1b_spatial import area_weights
from geo_obs_geo05_synthetic import load_boundary
from geo_obs_fsc_tcd_join import read_ds, same_grid, ROUTE

R=6371000.
PINS={
    "Copernicus_DSM_COG_10_N42_00_E001_00_DEM.tif":"dc92fae94fa1e78dedd5da1ec4864763baeeae67d6e11c7d5d3d26d1d2fe2bad",
    "Copernicus_DSM_COG_10_N42_00_E002_00_DEM.tif":"327c8c5fc6c630a89df61b17e84003b5fda1e169aff83824f1eece1509e0524d",
}
RANGES=tuple(sorted(set(range(60,1001,30))|set(range(1080,10001,90))|{5000,10000}))
ROLES_FSC=("snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags","cloud")
MARGIN_DEG=2.
BATCH=2048

def solar(t,lat,lon):
    """Approximate NOAA geometric solar vector in true local ENU; no refraction."""
    import numpy as np
    if t.utcoffset() is None or t.utcoffset().total_seconds()!=0:
        raise ValueError("UTC required")
    hour=t.hour+t.minute/60+t.second/3600
    days=(datetime(t.year+1,1,1,tzinfo=timezone.utc)-datetime(t.year,1,1,tzinfo=timezone.utc)).days
    g=2*math.pi/days*(t.timetuple().tm_yday-1+(hour-12)/24)
    eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
    dec=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
    p=np.radians(lat);h=np.radians((hour*60+eq+4*np.asarray(lon))/4-180)
    east=-np.cos(dec)*np.sin(h)
    north=np.cos(p)*np.sin(dec)-np.sin(p)*np.cos(dec)*np.cos(h)
    up=np.sin(p)*np.sin(dec)+np.cos(p)*np.cos(dec)*np.cos(h)
    return east,north,up,(np.degrees(np.arctan2(east,north))+360)%360,np.degrees(np.arcsin(np.clip(up,-1,1)))

def normal_incidence(gx,gy,e,n,u):
    import numpy as np
    return (u-gx*e-gy*n)/np.sqrt(1+gx*gx+gy*gy)

def sha_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

class Terrain:
    """Read pinned source DSM arrays, no resampling; sample geographic native cells."""
    def __init__(self,folder):
        import numpy as np
        import rasterio
        self.tiles=[]
        for name,digest in PINS.items():
            p=folder/name
            if p.stat().st_size>200_000_000 or sha_file(p)!=digest:
                raise ValueError("DEM identity mismatch")
            with rasterio.open(p) as ds:
                if ds.crs is None or ds.crs.to_epsg()!=4326 or ds.transform.b!=0 or ds.transform.d!=0 or ds.transform.a<=0 or ds.transform.e>=0:
                    raise ValueError("unexpected DEM grid")
                if ds.count!=1 or not (1/7200<=ds.res[0]<=1/1800 and 1/7200<=ds.res[1]<=1/1800):
                    raise ValueError("unexpected DEM spacing")
                a=ds.read(1,masked=True).astype(np.float32).filled(np.nan)
                self.tiles.append((ds.transform,a))
    def sample(self,lon,lat):
        import numpy as np
        lon,lat=np.broadcast_arrays(lon,lat)
        result=np.full(lon.shape,np.nan)
        for t,a in self.tiles:
            cc=np.floor((lon-t.c)/t.a).astype(int);rr=np.floor((lat-t.f)/t.e).astype(int)
            inside=(cc>=0)&(cc<a.shape[1])&(rr>=0)&(rr<a.shape[0])
            # At duplicated border postings, deterministic first valid tile wins.
            use=inside&(~np.isfinite(result))
            result[use]=a[rr[use],cc[use]]
        return result
    def slopes(self,lon,lat):
        """Centred differences at native cell centres, require all four neighbours."""
        import numpy as np
        lon=np.asarray(lon);lat=np.asarray(lat)
        gx=np.full(lon.shape,np.nan);gy=gx.copy();z=gx.copy()
        for t,a in self.tiles:
            c=np.floor((lon-t.c)/t.a).astype(int);r=np.floor((lat-t.f)/t.e).astype(int)
            i=np.flatnonzero((c>=0)&(c<a.shape[1])&(r>=0)&(r<a.shape[0])&(~np.isfinite(z)))
            if not i.size:
                continue
            xc=t.c+(c[i]+.5)*t.a;yc=t.f+(r[i]+.5)*t.e
            z[i]=a[r[i],c[i]]
            east=self.sample(xc+t.a,yc);west=self.sample(xc-t.a,yc)
            north=self.sample(xc,yc-t.e);south=self.sample(xc,yc+t.e)
            dx=R*np.radians(t.a)*np.cos(np.radians(yc));dy=R*np.radians(-t.e)
            gx[i]=(east-west)/(2*dx);gy[i]=(north-south)/(2*dy)
        return z,gx,gy

def ray_horizons(terrain,lon,lat,az,z0):
    """Sample exact sun azimuth on sphere; all sampled heights required for radius."""
    import numpy as np
    distances=np.asarray(RANGES,dtype=float)
    results={}
    p=np.radians(lat)[:,None];l=np.radians(lon)[:,None];a=np.radians(az)[:,None];d=distances[None,:]/R
    phi=np.arcsin(np.clip(np.sin(p)*np.cos(d)+np.cos(p)*np.sin(d)*np.cos(a),-1,1))
    lam=l+np.arctan2(np.sin(a)*np.sin(d)*np.cos(p),np.cos(d)-np.sin(p)*np.sin(phi))
    z=terrain.sample(np.degrees(lam),np.degrees(phi))
    angles=np.degrees(np.arctan2(z-z0[:,None]-distances**2/(2*R),distances))
    for radius in (5000,10000):
        vals=angles[:,distances<=radius]
        complete=np.isfinite(vals).all(axis=1)&np.isfinite(z0)
        h=np.full(len(z0),np.nan)
        h[complete]=np.maximum(0,vals[complete].max(axis=1))
        results[radius]=h
    common=np.isfinite(results[5000])&np.isfinite(results[10000])
    if np.any(results[10000][common]+1e-10<results[5000][common]):
        raise ValueError("nonmonotone horizon")
    return results

def classify(inc,el,h,margin=MARGIN_DEG):
    """Separately classify local slope, remote terrain and near-boundary ambiguity."""
    import numpy as np
    known=np.isfinite(inc)&np.isfinite(el)&np.isfinite(h)
    out=np.full(inc.shape,"UNKNOWN",dtype="<U16")
    # Convert cosine incidence to angular clearance above the local tangent.
    local=np.degrees(np.arcsin(np.clip(inc,-1,1)))
    out[known&(el<=0)]="NIGHT"
    day=known&(el>0)
    out[day&(local< -margin)]="SELF_SHADOW"
    out[day&(local>margin)&(el-h< -margin)]="CAST_SHADOW"
    out[day&(local>margin)&(el-h>margin)]="ILLUMINATED"
    out[day&(out=="UNKNOWN")]="MARGINAL"
    return out

def summarize(arr,w,terrain):
    import numpy as np
    og,toc,qo,qt,flags=(arr[k] for k in ("snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags"))
    joint=(og<=100)&(toc<=100)&(qo<=3)&(qt<=3)
    strict=joint&(qo<=1)&(qt<=1)
    fv=flags<=31;fs=fv&((flags&1)!=0)
    def area(m):
        return float(w[m].sum())
    def pct(a,b):
        return 100*a/b if b else None
    def avg(v,m):
        m=m&np.isfinite(v)
        return float(np.average(v[m],weights=w[m])) if area(m) else None
    total=float(w.sum());base={"area_m2":total,"qa03_area_m2":area(joint),"qa01_area_m2":area(strict),
         "solar_elevation_mean_deg":avg(terrain["el"],np.ones(w.shape,dtype=bool)),
         "solar_azimuth_mean_deg":avg(terrain["az"],np.ones(w.shape,dtype=bool)),
         "slope_mean_deg":avg(terrain["slope"],np.ones(w.shape,dtype=bool)),"radii":{}}
    for radius in (5000,10000):
        h=terrain[str(radius)];state=classify(terrain["inc"],terrain["el"],h)
        pred=(state=="SELF_SHADOW")|(state=="CAST_SHADOW")
        lit=state=="ILLUMINATED"
        # Common support, not classifier performance on excluded pixels.
        common=(pred|lit)&fv&joint
        tp=area(common&pred&fs);fp=area(common&pred&(~fs));tn=area(common&lit&(~fs));fn=area(common&lit&fs)
        rows=[]
        for s in ("SELF_SHADOW","CAST_SHADOW","ILLUMINATED","MARGINAL","UNKNOWN","NIGHT"):
            m=state==s;a=area(m);j=area(m&joint);st=area(m&strict)
            rows.append({"class":s,"area_m2":a,"qa03_area_m2":j,"qa01_area_m2":st,"qa_survival_pct":pct(st,j),
                         "flag_known_area_m2":area(m&fv),"hillshade_flag_area_m2":area(m&fs),
                         "mean_solar_clearance_deg":avg(terrain["el"]-h,m)})
        if not math.isclose(sum(x["area_m2"] for x in rows),total,rel_tol=1e-9,abs_tol=1e-4):
            raise ValueError("class area conservation")
        base["radii"][str(radius)]={"classes":rows,"comparison_common_area_m2":area(common),
          "flag_agreement_pct":pct(tp+tn,tp+fp+tn+fn),"flag_sensitivity_pct":pct(tp,tp+fn),
          "flag_specificity_pct":pct(tn,tn+fp),"confusion_area_m2":{"TP":tp,"FP":fp,"TN":tn,"FN":fn}}
    return base

def evaluate(manifest,site,day,dem):
    import numpy as np
    import rasterio
    from pyproj import Transformer
    from rasterio.windows import transform as win_transform
    if site not in ROUTE or day not in ("2026-12-07","2026-12-15"):
        raise ValueError("unapproved site/date")
    samples=[s for s in manifest["samples"] if s["tile"]==ROUTE[site] and s["date"]==day]
    if len(samples)!=1:
        raise ValueError("ambiguous sample")
    sample=samples[0]
    m=re.fullmatch(r"CLMS_WSI_FSC_020m_T31T[A-Z]{2}_(\d{8}T\d{6})_S2[A-D]_V200",sample["name"])
    if not m:
        raise ValueError("unverified nominal sensing timestamp")
    t=datetime.strptime(m.group(1),"%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
    if t.date().isoformat()!=day:
        raise ValueError("date mismatch")
    g,source=load_boundary(site);http=HTTP();client=s3_client("official_default")
    if client is None:
        raise ValueError("credentials absent")
    report={"schema":"geo-obs-terrain/0.1","executed_utc":now(),"commit":os.getenv("GITHUB_SHA"),"site":site,"date":day,
            "sample":sample,"nominal_sensing_utc":t.isoformat(),"geometry":source,"dem_sha256":PINS,
            "ledger_eligible":False,"is_synthetic":False,"observation_class":"terrain_satellite_diagnostic",
            "source_attribution":"Copernicus DEM GLO-30, DLR/Airbus/ESA/EU; European Union Copernicus Land Monitoring Service FSC",
            "scope":"DSM cell-centre approximation, geometric solar position; 5/10km ray radii, 2deg sensitivity band. No independent snow truth or definitive cast shadow map.",
            "assets":{}}
    dem_model=Terrain(dem)
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),ExitStack() as stack:
        ds={};assets={}
        inventory=(list_nodes(http,sample["id"]),product_s3path(http,sample["id"],sample["name"]))
        for role in ROLES_FSC:
            d,a,p=read_ds(stack,http,client,sample,role,ROLES["FSC"][role],inventory)
            ds[role]=d;assets[role]=a;report["assets"][role]={"path":p}
        base=ds["snow_ground"]
        if any(not same_grid(base,d) for d in ds.values()):
            raise ValueError("grid mismatch")
        win,weights=area_weights(g,base,resolution=20)
        if win is None or not math.isclose(float(weights.sum()),float(g.area),rel_tol=1e-8,abs_tol=.001):
            raise ValueError("incomplete FSC support")
        rr,cc=np.where(weights>0);tf=win_transform(win,base.transform)
        x=tf.c+(cc+.5)*20;y=tf.f-(rr+.5)*20
        lon,lat=Transformer.from_crs(32631,4326,always_xy=True).transform(x,y)
        full={k:d.read(1,window=win) for k,d in ds.items()}
        arr={k:v[rr,cc] for k,v in full.items()}
        for k,a in assets.items():
            report["assets"][k]["transfer_evidence"]=a.transfer_evidence({site:sha(full[k].tobytes())})
        e,n,u,az,el=solar(t,lat,lon)
        z,gx,gy=dem_model.slopes(lon,lat)
        inc=normal_incidence(gx,gy,e,n,u);slope=np.degrees(np.arctan(np.hypot(gx,gy)))
        h5=[];h10=[]
        for i in range(0,len(rr),BATCH):
            sl=slice(i,i+BATCH)
            h=ray_horizons(dem_model,lon[sl],lat[sl],az[sl],z[sl])
            h5.append(h[5000]);h10.append(h[10000])
        terrain={"az":az,"el":el,"inc":inc,"slope":slope,"5000":np.concatenate(h5),"10000":np.concatenate(h10)}
        report["diagnostic"]=summarize(arr,weights[rr,cc],terrain)
        report["gate"]="COMPLETE_DIAGNOSTIC";report["http_requests"]=http.requests;report["http_bytes_received"]=http.transferred
    return report

def self_test():
    import numpy as np
    t=datetime(2026,12,7,10,49,29,tzinfo=timezone.utc)
    e,n,u,az,el=solar(t,np.array([42.34]),np.array([1.90]))
    assert abs(float(el[0])-23.93212)<.001 and abs(float(az[0])-166.22502)<.001
    assert np.allclose(e*e+n*n+u*u,1)
    assert np.allclose(normal_incidence(0,0,e,n,u),u)
    # North-facing slope rises toward south; steep enough to self-shadow.
    assert normal_incidence(0,-1,e,n,u)[0]<0
    st=classify(np.array([-.5,.5,.5,.5,np.nan]),np.array([24.]*5),np.array([0.,30.,10.,23.,10.]))
    assert st.tolist()==["SELF_SHADOW","CAST_SHADOW","ILLUMINATED","MARGINAL","UNKNOWN"]
    class Flat:
        def sample(self,lon,lat):
            return np.full(lon.shape,1500.)
    h=ray_horizons(Flat(),np.array([1.9]),np.array([42.34]),az,np.array([1500.]))
    assert h[5000][0]==h[10000][0]==0
    class Missing:
        def sample(self,lon,lat):
            a=np.full(lon.shape,1500.);a[:,-1]=np.nan;return a
    h=ray_horizons(Missing(),np.array([1.9]),np.array([42.34]),az,np.array([1500.]))
    assert h[5000][0]==0 and np.isnan(h[10000][0])
    print("GEO-OBS terrain solar, normal, horizon and missing-data checks PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true");p.add_argument("--manifest",type=Path)
    p.add_argument("--dem",type=Path);p.add_argument("--site");p.add_argument("--date");p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not all((a.manifest,a.dem,a.site,a.date,a.out)):
        p.error("manifest, dem, site, date, out required")
    raw=a.manifest.read_bytes()
    try:
        r=evaluate(json.loads(raw),a.site,a.date,a.dem)
    except Exception as exc:
        r={"schema":"geo-obs-terrain/0.1","site":a.site,"date":a.date,"gate":"ERROR","ledger_eligible":False,**safe_error(exc)}
    r["manifest_sha256"]=sha(raw);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write("\n")
    print("terrain gate="+r["gate"])
    return 0 if r["gate"]=="COMPLETE_DIAGNOSTIC" else 2
if __name__=="__main__":
    raise SystemExit(main())
