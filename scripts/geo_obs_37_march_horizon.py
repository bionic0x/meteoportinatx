#!/usr/bin/env python3
"""March exact XML solar-corner diagnostic, full 5/10km DSM rays, no optical data."""
import argparse, json, hashlib, io, subprocess, zipfile
from pathlib import Path
import numpy as np
from pyproj import Transformer, Geod
from geo_obs_terrain import Terrain, PINS
BOUNDS=(390440,4711060,391440,4712060)
SENSING="2025-03-15T10:59:36.321167Z"
XML_SHA="b845c8a9a76f93bf8ad85c997de81c392fcbb8c2a4bb1dc57de84eb6514179ef"
SOURCE_SHA="b397d65c951c03ab9a54be59a989bb204f1f6403b75da933aae7270c714fb0a8"
DEM_SHA="78279b36c35e5d6acae458c2173d034435f154c0e1eb775dee5da47e8ba4f3c2"
# Frozen four surrounding sun-grid nodes extracted locally from the verified original tile XML.
ZENITH=np.array([[46.7045,46.6888],[46.6616,46.6458]])
AZIMUTH=np.array([[158.289,158.368],[158.278,158.358]])
def canon(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def source(artifact,zip_hash,receipt_hash):
    b=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{artifact}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert sha(b)==zip_hash
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        assert len(z.namelist())==1 and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==receipt_hash==sha(canon(d))
    return d
def grid():
    l,b,r,t=BOUNDS;x,y=np.meshgrid(np.arange(l+10,r,20),np.arange(t-10,b,-20))
    i=(4800000-y)/5000-17;j=(x-300000)/5000-18
    assert ((i>=0)&(i<=1)&(j>=0)&(j<=1)).all()
    def interp(a):return a[0,0]*(1-i)*(1-j)+a[0,1]*(1-i)*j+a[1,0]*i*(1-j)+a[1,1]*i*j
    lon,lat=Transformer.from_crs(32631,4326,always_xy=True).transform(x,y)
    return x,y,lon,lat,interp(AZIMUTH),90-interp(ZENITH)
def horizons(terrain,step):
    x,y,lon,lat,az,el=grid();z0=terrain.sample(lon,lat)
    # Exact geodesic from every pixel centre, no grid convergence approximation.
    geod=Geod(ellps="WGS84");h=np.full(x.shape,-np.inf);complete=np.isfinite(z0);out={}
    distances=sorted(set(range(step,10001,step))|{1000,2000,5000,10000})
    for d in distances:
        a,b,_=geod.fwd(lon,lat,az,np.full(lon.shape,d,dtype=float));v=terrain.sample(a,b)
        complete&=np.isfinite(v)
        ang=np.degrees(np.arctan2(v-z0-d*d/(2*6371000.),d))
        h=np.maximum(h,np.where(np.isfinite(ang),ang,-np.inf))
        if d in (1000,2000,5000,10000):
            q=np.where(complete,h,np.nan);out[str(d)]=[float(a) if np.isfinite(a) else None for a in q.ravel()]
    return z0,el,out
def selftest():
    class Flat:
        def sample(self,lon,lat):return np.full(lon.shape,2000.)
    z,el,hs=horizons(Flat(),30)
    assert z.shape==(50,50) and np.all(el>43) and max(hs["10000"])<0
    print("Flat geodesic horizon and solar interpolation PASS")
def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--dem",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest();return 0
    s=source(17359342929,"3b29beef6f9402e434696b0cb48acbab377ad109ba479c53396f51c9c949ac4f",SOURCE_SHA);c=next(c for c in s["cases"] if c["case"]=="T31TCH_03")
    assert tuple(c["parent"]["case"][5])==BOUNDS and c["sensing_time"]==SENSING and c["assets"]["tile_xml"]["sha256"]==XML_SHA
    old=source(17335367415,"0e936a28a343f2ee99675f0136c09b7757f468bf42d0252cc41df96d26057564",DEM_SHA)
    assert old["dem_sha256"]==PINS
    prev=next(x for x in old["cases"] if tuple(x["extent_m"])==BOUNDS)
    t=Terrain(a.dem);rows={}
    for step in (15,30,60):
        z,el,hs=horizons(t,step)
        assert np.array_equal(z.ravel(),np.array(prev["fields"]["elevation_m"]))
        rows[str(step)]=hs
    _,_,_,_,az,el=grid()
    out={"schema":"geo-obs37-march-extended-horizon/1","source_receipt_sha256":SOURCE_SHA,"prior_dem_receipt_sha256":DEM_SHA,"tile_xml_sha256":XML_SHA,"dem_sha256":PINS,"sensing_time":SENSING,"extent_m":BOUNDS,"shape":[50,50],"row_order":"north_to_south","column_order":"west_to_east","solar_azimuth_deg":az.ravel().tolist(),"solar_elevation_deg":el.ravel().tolist(),"elevation_m":z.ravel().tolist(),"horizon_deg":rows,"scope":"Sampled geodesic terrain horizons with frozen locally extracted XML corners; source XML identity verified via protected receipt, corners not independently reread by public CI. No optical data, no physical validation.","physical_validation":False,"ledger_eligible":False}
    out["sha256_receipt"]=sha(canon(out))
    with a.out.open("xb") as f:f.write(canon(out))
    print("Extended DSM 2500 pixels, three steps, four radii")
    return 0
if __name__=="__main__":raise SystemExit(main())
