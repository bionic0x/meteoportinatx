#!/usr/bin/env python3
"""Independent spectral SW slope-plane projection on exact Gaussian nominal support."""
import argparse
from datetime import datetime,timezone,timedelta
import io,json,math,subprocess,zipfile
from pathlib import Path
from geo_obs_gfs_sflux_ranges import section3,ranges,FIELDS,LEADS
from geo_obs_slope_coupling import source
from geo_obs_native_dem_replay import make_geometry,RES
from geo_obs_geo05_synthetic import load_boundary
from geo_obs_terrain import Terrain,solar,normal_incidence,ray_horizons,classify,PINS
from geo_obs_spatial_operator import canonical,sha

START=datetime(2026,12,20,9,tzinfo=timezone.utc)
ZIP_SHA="e3346d3e4e0984b35bb393bbbb7864c7b93d9b4febad243294939b170acbafde"
ORIG="db37a7519d59cbaf2c6fe0fcd475e05e53f7de340fd82532538e8c72b99a047f"
GRID="d148232363f3ee97381b5e143fbcafa51d8f4a175c020e0da1a481f9d43f17da"
SITES=("masella","la-molina","grandvalira")

def read_native(archive=None):
    import eccodes as ec
    import numpy as np
    raw=Path(archive).read_bytes() if archive else subprocess.run(["gh","api","repos/bionic0x/meteoportinatx/actions/artifacts/17335097994/zip"],capture_output=True,check=True,timeout=120).stdout
    if len(raw)!=34247307 or sha(raw)!=ZIP_SHA:raise ValueError("archive identity")
    prefix="geo-obs-gfs-sflux-ranges/"
    data={};axis=None;errors={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:raise ValueError("ZIP integrity")
        d=json.loads(z.read(prefix+"receipt.json"));h=d.pop("sha256_receipt")
        if h!=ORIG or sha(canonical(d))!=h:raise ValueError("original capture")
        for row in d["rows"]:
            field,lead=row["field"],row["lead_h"]
            b=z.read(prefix+row["file"])
            idx=z.read(prefix+f"pinned-indices/gfs-sflux-{lead:03d}.idx")
            if sha(idx)!=row["index_sha256"] or list(ranges(idx,lead)[field])!=row["range"] or len(b)!=row["bytes"] or sha(b)!=row["sha256"] or section3(b)!=GRID:raise ValueError("source range/grid")
            gid=ec.codes_new_from_message(b)
            try:
                keys=("centre","dataDate","dataTime","discipline","parameterCategory","parameterNumber","typeOfLevel","stepType","stepUnits","startStep","endStep","units","gridType","Ni","Nj","iScansNegatively","jScansPositively","jPointsAreConsecutive","alternativeRowScanning")
                m={k:ec.codes_get(gid,k) for k in keys}
                if (m["centre"],m["dataDate"],m["dataTime"],m["discipline"],m["parameterCategory"],m["typeOfLevel"],m["stepType"],m["stepUnits"],m["startStep"],m["endStep"],m["gridType"],m["Ni"],m["Nj"])!=("kwbc",20261219,1800,0,4,"surface","avg",1,12,lead,"regular_gg",3072,1536) or m["parameterNumber"] not in FIELDS[field] or m["units"].replace(" ","") not in ("Wm**-2","Wm-2","W/m^2","W/m2"):raise ValueError("metadata")
                if any(m[k] for k in ("iScansNegatively","jScansPositively","jPointsAreConsecutive","alternativeRowScanning")):raise ValueError("unsupported scanning")
                lat=np.asarray(ec.codes_get_array(gid,"distinctLatitudes"));lon=np.asarray(ec.codes_get_array(gid,"distinctLongitudes"))
                if lat.shape!=(1536,) or lon.shape!=(3072,) or not np.all(np.diff(lat)<0) or not np.all(np.diff(lon)>0):raise ValueError("native axes")
                if axis is None:axis=(lat,lon)
                elif not np.array_equal(lat,axis[0]) or not np.array_equal(lon,axis[1]):raise ValueError("axes differ")
                ii=np.flatnonzero((lat>41.8)&(lat<43.2));jj=np.flatnonzero((lon>.8)&(lon<3.2))
                values=np.asarray(ec.codes_get_values(gid)).reshape(1536,3072)
                # Independent ecCodes native nearest-node cross-check on all regional samples.
                sampled={}
                for i in ii:
                    for j in jj:
                        v=float(values[i,j])
                        if not math.isfinite(v) or not 0<=v<=1600:raise ValueError("invalid native flux")
                        sampled[(int(i),int(j))]=v
                for i,j in (next(iter(sampled)),next(reversed(sampled))):
                    p=ec.codes_grib_find_nearest(gid,float(lat[i]),float(lon[j]))[0]
                    if abs(p["lat"]-lat[i])>1e-8 or abs(p["lon"]-lon[j])>1e-8 or abs(p["value"]-sampled[i,j])>1e-8:raise ValueError("native scanning cross-check")
                data[field,lead]=sampled
                errors[field,lead]=2.**ec.codes_get(gid,"binaryScaleFactor")*10.**(-ec.codes_get(gid,"decimalScaleFactor"))
            finally:ec.codes_release(gid)
    if set(data)!={(f,h) for f in FIELDS for h in LEADS}:raise ValueError("message inventory")
    nodes={}
    for i,j in data["DSWRF",15]:
        v={f:2*data[f,18][i,j]-data[f,15][i,j] for f in FIELDS}
        beam=v["VBDSF"]+v["NBDSF"];diff=v["VDDSF"]+v["NDDSF"]
        residual=v["DSWRF"]-beam-diff
        resolution=sum(2*errors[f,18]+errors[f,15] for f in FIELDS)
        nodes[i,j]={"lat":float(axis[0][i]),"lon":float(axis[1][j]),"global":v["DSWRF"],"beam":beam,"diffuse":diff,
            "spectral":v,"closure_residual":residual,"conditional_quantization_sensitivity":resolution,
            "valid":all(0<=x<=1600 for x in v.values()) and abs(residual)<=resolution+1e-8}
    return axis,nodes

def sw_projection(beam,diff,ghi,up,lo,hi,view,albedo=.8):
    if not all(math.isfinite(x) for x in (beam,diff,ghi,up,lo,hi,view,albedo)) or not(0<=lo<=hi<=1 and 0<=view<=1 and 0<=albedo<=1 and min(beam,diff,ghi)>=0):raise ValueError("SW domain")
    if beam and (up<.05 or beam/up>1415):return None
    dni=beam/up if beam else 0.
    reflected=ghi*albedo*(1-view)
    return [dni*lo+diff*view+reflected,dni*hi+diff*view+reflected]

def run(dem,archive=None):
    import numpy as np
    from shapely.geometry import box
    from shapely.ops import transform
    from shapely import segmentize
    from pyproj import Transformer
    axis,nodes=read_native(archive);lat_axis,lon_axis=axis
    terrain=Terrain(dem);old=source();oldsites={s["site"]:s for s in old["rows"]}
    utm=Transformer.from_crs(4326,32631,always_xy=True).transform
    windows={}
    for (i,j),n in nodes.items():
        l=(lon_axis[j-1]+lon_axis[j])/2;r=(lon_axis[j]+lon_axis[j+1])/2
        b=(lat_axis[i+1]+lat_axis[i])/2;t=(lat_axis[i-1]+lat_axis[i])/2
        p=transform(utm,segmentize(box(float(l),float(b),float(r),float(t)),.001))
        ups=[]
        for o in range(0,10800,300):
            _,_,u,_,_=solar(START+timedelta(seconds=o+150),np.array([n["lat"]]),np.array([n["lon"]]))
            ups.append(max(0.,float(u[0])))
        windows[i,j]=(p,math.fsum(ups)/len(ups))
    sites=[]
    for site in SITES:
        sp,_,area,records,lon,lat,z,gx,gy=make_geometry(terrain,site)
        prior={x["cell_id"]:x for x in oldsites[site]["cells"]}
        boundary,_=load_boundary(site);lo=np.zeros(len(records));hi=lo.copy();unknown=np.zeros(len(records),bool)
        for o in range(0,10800,300):
            e,n,u,az,el=solar(START+timedelta(seconds=o+150),lat,lon)
            inc=normal_incidence(gx,gy,e,n,u);h=ray_horizons(terrain,lon,lat,az,z)[10000]
            cls=classify(inc,el,h);v=np.maximum(0.,inc)
            lo+=np.where(cls=="ILLUMINATED",v,0.);hi+=np.where((cls=="ILLUMINATED")|(cls=="MARGINAL"),v,0.)
            unknown|=cls=="UNKNOWN"
        lo/=36;hi/=36
        fields=[]
        for k,x in enumerate(records):
            p=prior[x["cell_id"]]
            if any(p[a]!=x[a] for a in ("area_m2","lat","lon")):raise ValueError("frozen geometry mismatch")
            ix,iy=map(int,x["cell_id"].split(":"));poly=boundary.intersection(box(ix*RES,iy*RES,(ix+1)*RES,(iy+1)*RES))
            view=p.get("tilted_sky_factors",{}).get("10000",{}).get("linear")
            pieces=[];covered=0.
            for ij,(foot,up) in windows.items():
                if not poly.intersects(foot):continue
                a=float(poly.intersection(foot).area)
                if a<=1e-8:continue
                covered+=a;n=nodes[ij];sw=None
                if n["valid"] and view is not None and not unknown[k]:
                    sw=sw_projection(n["beam"],n["diffuse"],n["global"],up,float(lo[k]),float(hi[k]),view)
                pieces.append({"native_ij":ij,"native_latlon":[n["lat"],n["lon"]],"area_m2":a,
                    "horizontal_components":[n["global"],n["beam"],n["diffuse"]],"slope_sw_w_m2":sw})
            if not math.isclose(covered,x["area_m2"],abs_tol=.001,rel_tol=1e-9):raise ArithmeticError("nominal Gaussian support area closure")
            good=[q for q in pieces if q["slope_sw_w_m2"] is not None];known=math.fsum(q["area_m2"] for q in good)
            flux=[math.fsum(q["area_m2"]*q["slope_sw_w_m2"][i] for q in good)/known for i in (0,1)] if known else None
            fields.append({"cell_id":x["cell_id"],"area_m2":x["area_m2"],"known_area_m2":known,
                "slope_sw_w_m2":flux if math.isclose(known,x["area_m2"],abs_tol=.001,rel_tol=1e-9) else None,"pieces":pieces})
        allpieces=[q for x in fields for q in x["pieces"] if q["slope_sw_w_m2"] is not None]
        goodarea=math.fsum(q["area_m2"] for q in allpieces)
        def avg(key,i):return math.fsum(q["area_m2"]*q[key][i] for q in allpieces)/goodarea if goodarea else None
        sites.append({"site":site,"area_m2":area,"known_area_m2":goodarea,"complete_cells":sum(x["slope_sw_w_m2"] is not None for x in fields),
            "coverage_pct":100*goodarea/area,"horizontal_sw_w_m2":[avg("horizontal_components",i) for i in range(3)],
            "slope_sw_w_m2":[avg("slope_sw_w_m2",i) for i in (0,1)],"fields":fields})
    return {"schema":"geo-obs-gfs-gaussian-slope-sw/0.1","source_zip_sha256":ZIP_SHA,"grid_sha256":GRID,"dem_sha256":PINS,
        "window_start_utc":START.isoformat(),"native_nodes":[{"ij":ij,**n} for ij,n in nodes.items()],"rows":sites,
        "operational":False,"physical_validation":False,"ledger_eligible":False,
        "limitations":["Exact native Gaussian coordinates; midpoint nominal support not actual model cell area; clipped in UTM with densified edges.",
        "Native 3h beam/diffuse means, constant effective DNI, isotropic diffuse, single-bounce .8 surrounding reflectance, marginal shading scenarios not bounds.",
        "DSM representative point, planar area-weighted slope-plane diagnostic; no LW or other GFS forcing captured here; never mix with Dec18 IFS.",
        "Complex packing error unavailable; spectral closure within quantization sensitivity only."]}

def self_test():
    assert sw_projection(50,150,200,.5,.5,.5,1)==[200,200]
    assert sw_projection(50,150,200,.5,0,.5,1)==[150,200]
    assert sw_projection(50,150,200,.01,0,.5,1) is None

def main():
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--dem",type=Path);p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return
    if not a.dem or not a.out:p.error("--dem and --out required")
    d=run(a.dem,a.archive);d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("GFS terrain",[{k:v for k,v in x.items() if k!="fields"} for x in d["rows"]])
if __name__=="__main__":main()
