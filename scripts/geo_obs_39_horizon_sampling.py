#!/usr/bin/env python3
"""Locate horizon maxima and distinguish native-cell sampling from bilinear interpolation."""
import argparse, io, json, subprocess, zipfile
from pathlib import Path
import numpy as np
from pyproj import Geod
import geo_obs_37_march_horizon as m
from geo_obs_terrain import Terrain, PINS
ART=17362256864
ZIP_SHA="91a5e6f86b738aec4a10091f4de1e6e99227a318259bdf3e914d673b42fb58d2"
RECEIPT_SHA="d0ec6f0429ae8bbd39bc5f54b998a80d0899486eb6952629cc3f18cb4c7e71b2"
def prior():
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],stdout=subprocess.PIPE,check=True,timeout=30).stdout
    assert len(raw)==271052 and m.sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["march-extended-horizon.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==RECEIPT_SHA==m.sha(m.canon(d))
    assert d["dem_sha256"]==PINS and tuple(d["extent_m"])==m.BOUNDS and d["shape"]==[50,50] and d["sensing_time"]==m.SENSING
    return d
def bilinear(terrain,lon,lat):
    """Interpolate four native cell centres; no missing corner fill or extrapolation."""
    lon,lat=np.broadcast_arrays(lon,lat);out=np.full(lon.shape,np.nan)
    for t,a in terrain.tiles:
        c=(lon-t.c)/t.a-.5;r=(lat-t.f)/t.e-.5
        i=np.floor(c).astype(int);j=np.floor(r).astype(int)
        inside=(i>=0)&(j>=0)&(i+1<a.shape[1])&(j+1<a.shape[0])&(~np.isfinite(out))
        if not inside.any():continue
        ii=i[inside];jj=j[inside];u=c[inside]-ii;v=r[inside]-jj
        q=np.stack([a[jj,ii],a[jj,ii+1],a[jj+1,ii],a[jj+1,ii+1]])
        val=(1-u)*(1-v)*q[0]+u*(1-v)*q[1]+(1-u)*v*q[2]+u*v*q[3]
        val[~np.isfinite(q).all(axis=0)]=np.nan
        out[inside]=val
    return out
def cell(terrain,lon,lat):
    """Identify sampled native raster cell centre (not exact ray/cell intersection)."""
    out=np.full(lon.shape,-1,int);rr=out.copy();cc=out.copy()
    for k,(t,a) in enumerate(terrain.tiles):
        c=np.floor((lon-t.c)/t.a).astype(int);r=np.floor((lat-t.f)/t.e).astype(int)
        i=(r>=0)&(c>=0)&(r<a.shape[0])&(c<a.shape[1])&(out<0)
        valid=i.copy();valid[i]=np.isfinite(a[r[i],c[i]])
        out[valid]=k;rr[valid]=r[valid];cc[valid]=c[valid]
    return out,rr,cc
def values(a):
    return [float(x) if np.isfinite(x) else None for x in a.ravel()]
def calculate(terrain,step,mode,limit):
    _,_,lon,lat,az,el=m.grid();sampler=terrain.sample if mode=="native" else lambda x,y:bilinear(terrain,x,y)
    z0=sampler(lon,lat);h=np.full(lon.shape,-np.inf);at=np.zeros(lon.shape);zh=np.full(lon.shape,np.nan)
    complete=np.isfinite(z0);geod=Geod(ellps="WGS84");out={}
    radii=[r for r in (1000,2000,5000,10000) if r<=limit]
    for d in sorted(set(range(step,limit+1,step))|set(radii)):
        lo,la,_=geod.fwd(lon,lat,az,np.full(lon.shape,d,dtype=float));v=sampler(lo,la)
        complete&=np.isfinite(v)
        ang=np.degrees(np.arctan2(v-z0-d*d/(2*6371000.),d))
        better=np.isfinite(ang)&(ang>h);h[better]=ang[better];at[better]=d;zh[better]=v[better]
        if d in radii:
            lo,la,_=geod.fwd(lon,lat,az,at)
            tile,row,col=cell(terrain,lo,la)
            out[str(d)]={"horizon_deg":values(np.where(complete,h,np.nan)),"argmax_distance_m":values(np.where(complete,at,np.nan)),"obstacle_height_m":values(np.where(complete,zh,np.nan)),"native_tile":values(np.where(complete,tile,np.nan)),"native_row":values(np.where(complete,row,np.nan)),"native_col":values(np.where(complete,col,np.nan))}
    return values(z0),out
def selftest():
    from affine import Affine
    class Tiny:tiles=[(Affine(1,0,0,0,-1,3),np.array([[1.,2.,3.],[4.,5.,6.],[7.,8.,9.]]))]
    t=Tiny()
    assert np.allclose(bilinear(t,np.array([1.,1.5]),np.array([2.,1.5])),[3.,5.])
    assert np.isnan(bilinear(t,np.array([0.]),np.array([1.5]))[0])
    t.tiles[0][1][0,0]=np.nan
    assert np.isnan(bilinear(t,np.array([1.]),np.array([2.]))[0])
    print("Bilinear four-corner support and missing corner tests PASS")
def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--dem",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:selftest();return 0
    d=prior();t=Terrain(a.dem);rows={};origin={}
    for mode in ("native","bilinear"):
        rows[mode]={}
        for step in (5,15,30,60):
            z,hs=calculate(t,step,mode,1000 if step==5 else 10000)
            if mode in origin:assert z==origin[mode]
            origin[mode]=z;rows[mode][str(step)]=hs
            if mode=="native" and step!=5:
                assert z==d["elevation_m"]
                for radius,v in hs.items():
                    assert np.allclose(np.array(v["horizon_deg"],float),np.array(d["horizon_deg"][str(step)][radius],float),rtol=0,atol=1e-10,equal_nan=True)
    _,_,lon,lat,az,el=m.grid()
    out={"schema":"geo-obs39-native-bilinear-horizon/1","prior_horizon_receipt_sha256":RECEIPT_SHA,"source_native_receipt_sha256":m.SOURCE_SHA,"dem_sha256":PINS,"extent_m":m.BOUNDS,"shape":[50,50],"row_order":"north_to_south","column_order":"west_to_east","sensing_time":m.SENSING,"solar_azimuth_deg":values(az),"solar_elevation_deg":values(el),"origin_elevation_m":origin,"rays":rows,"tile_order":list(PINS),"scope":"Nearest native cell versus four-centre bilinear DSM, consistent origin per method. Exact geodesic sampled points, argmax location not a continuous terrain intersection. 5m first kilometre sensitivity; 15/30/60m to 10km. Native cell indices locate sampled obstacles, not proof of actual shadow.","physical_validation":False,"ledger_eligible":False}
    out["sha256_receipt"]=m.sha(m.canon(out))
    with a.out.open("xb") as f:f.write(m.canon(out))
    print("Native replay exact; bilinear and argmax support computed on 2500 cells")
    return 0
if __name__=="__main__":raise SystemExit(main())
