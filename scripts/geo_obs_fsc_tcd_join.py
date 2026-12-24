#!/usr/bin/env python3
"""Frozen FSC/TCD/QAFLAGS joint diagnostics; not independent validation."""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
from geo_obs_e1b_raster_probe import HTTP, s3_client, safe_error, list_nodes, product_s3path, open_asset, suffix, ROLES, canonical, sha, now
from geo_obs_geo05_synthetic import load_boundary
from geo_obs_e1b_spatial import area_weights, hist
from geo_obs_tcd_native import TILES

ROUTE={"masella":"T31TDG","la-molina":"T31TDG","grandvalira":"T31TCH"}
ROLES_FSC=("snow_ground","snow_canopy","ground_quality","canopy_quality","quality_flags","cloud")
MAX_MOSAIC_CELLS=2000000
BATCH=4096

def read_ds(stack,http,client,s,role,expected_suffix=None,inventory=None):
    import rasterio
    from rasterio.io import MemoryFile
    nodes,p=inventory if inventory is not None else (list_nodes(http,s["id"]),product_s3path(http,s["id"],s["name"]))
    if expected_suffix is None:
        candidates=[n for n in nodes if not n["children"] and n["path"][-1].lower().endswith((".tif",".tiff"))]
    else:
        candidates=[n for n in nodes if not n["children"] and suffix(n["path"][-1],expected_suffix)]
    if len(candidates)!=1:
        raise ValueError("ambiguous native raster")
    n=candidates[0]; a=open_asset(http,s["id"],n,None,client,p)
    if a.mode=="BOUNDED_FULL_ASSET":
        mem=stack.enter_context(MemoryFile(a.reader.getvalue()));ds=stack.enter_context(mem.open())
    else:
        filename=role+".tif"
        def opener(name,mode="rb"):
            if str(name).split("/")[-1]!=filename or "w" in mode:
                raise FileNotFoundError("no sidecar access")
            a.reader.seek(0)
            return a.reader
        ds=stack.enter_context(rasterio.open(filename,opener=opener))
    if ds.count!=1 or ds.dtypes[0]!="uint8":
        raise ValueError("unexpected native band")
    return ds,a,n["path"]

def same_grid(a,b):
    return (a.crs,a.transform,a.shape)==(b.crs,b.transform,b.shape)

def mosaic(wbounds,datasets):
    """Integer-grid copy only; reject overlaps, leave absent cells unknown."""
    import numpy as np
    from affine import Affine
    from rasterio.windows import Window, from_bounds
    l,b,r,t=wbounds
    l=math.floor(l/10)*10;b=math.floor(b/10)*10;r=math.ceil(r/10)*10;t=math.ceil(t/10)*10
    width=int((r-l)/10);height=int((t-b)/10)
    if width<=0 or height<=0 or width*height>MAX_MOSAIC_CELLS:
        raise ValueError("mosaic cell budget")
    d=np.full((height,width),255,dtype=np.uint8);q=d.copy(); occupied=np.zeros(d.shape,dtype=bool)
    receipt={}
    for tile,(ds,qs) in datasets.items():
        ll=max(l,ds.bounds.left);rr=min(r,ds.bounds.right);bb=max(b,ds.bounds.bottom);tt=min(t,ds.bounds.top)
        if ll>=rr or bb>=tt:
            continue
        w=from_bounds(ll,bb,rr,tt,ds.transform)
        w=Window(*(int(round(x)) for x in (w.col_off,w.row_off,w.width,w.height)))
        a=ds.read(1,window=w);c=qs.read(1,window=w)
        x=int((ll-l)/10);y=int((t-tt)/10);sl=(slice(y,y+a.shape[0]),slice(x,x+a.shape[1]))
        if occupied[sl].any():
            raise ValueError("overlapping source tiles")
        occupied[sl]=True;d[sl]=a;q[sl]=c
        receipt[tile]={"window":[int(w.col_off),int(w.row_off),int(w.width),int(w.height)],
                       "density_sha256":sha(a.tobytes()),"confidence_sha256":sha(c.tobytes())}
    return d,q,occupied,Affine(10,0,l,0,-10,t),receipt

def pixel_polys(transform,rows,cols):
    import shapely
    x=transform.c+cols*20;y=transform.f-rows*20
    return shapely.box(x,y-20,x+20,y)

def transform_polys(polys):
    import shapely
    from pyproj import Transformer
    tr=Transformer.from_crs(32631,3035,always_xy=True)
    return shapely.transform(shapely.segmentize(polys,2),tr.transform,interleaved=False)

def aggregate_batch(polys,density,confidence,occupied,t):
    """Native 10m intersections in EPSG:3035. Missing area never renormalized."""
    import numpy as np
    import shapely
    n=len(polys); bounds=shapely.bounds(polys); total=shapely.area(polys)
    c0=np.floor((bounds[:,0]-t.c)/10).astype(int);r0=np.floor((t.f-bounds[:,3])/10).astype(int)
    c1=np.ceil((bounds[:,2]-t.c)/10).astype(int);r1=np.ceil((t.f-bounds[:,1])/10).astype(int)
    nx=int((c1-c0).max());ny=int((r1-r0).max())
    if nx*ny>100 or np.any(total<=0):
        raise ValueError("cross-grid cell budget")
    coverage=np.zeros(n);valid=np.zeros(n);s=np.zeros(n);ss=np.zeros(n);lo=np.full(n,101.);hi=np.full(n,-1.)
    qarea=np.zeros(n);qsum=np.zeros(n);tree=np.zeros(n)
    for dy in range(ny):
        for dx in range(nx):
            rr=r0+dy;cc=c0+dx
            idx=np.flatnonzero((rr>=0)&(cc>=0)&(rr<density.shape[0])&(cc<density.shape[1])&(rr<r1)&(cc<c1))
            if not idx.size:
                continue
            r=rr[idx];c=cc[idx];x=t.c+c*10;y=t.f-r*10
            w=shapely.area(shapely.intersection(polys[idx],shapely.box(x,y-10,x+10,y)))
            v=density[r,c].astype(float);q=confidence[r,c].astype(float)
            ok=occupied[r,c]&(w>0)
            coverage[idx]+=w*ok
            good=ok&(v<=100)
            ww=w*good
            valid[idx]+=ww;s[idx]+=ww*v;ss[idx]+=ww*v*v
            ii=idx[good];lo[ii]=np.minimum(lo[ii],v[good]);hi[ii]=np.maximum(hi[ii],v[good])
            pos=good&(v>0);tree[idx]+=w*pos
            # Native numeric confidence only; no threshold or inferred probability.
            qok=pos&(q<=100)
            qarea[idx]+=w*qok;qsum[idx]+=w*qok*q
    if np.any(coverage>total*(1+1e-8)) or np.any(valid>coverage+1e-6):
        raise ValueError("area conservation failed")
    full=np.isclose(valid,total,rtol=1e-6,atol=1e-6)
    mean=np.divide(s,valid,out=np.full(n,np.nan),where=full)
    var=np.divide(ss,valid,out=np.full(n,np.nan),where=full)-mean*mean
    std=np.sqrt(np.maximum(0,var));span=np.where(full,hi-lo,np.nan)
    qm=np.divide(qsum,qarea,out=np.full(n,np.nan),where=(qarea>0)&np.isclose(qarea,tree,rtol=1e-6,atol=1e-6)&full)
    return {"mean":mean,"std":std,"range":span,"confidence_mean_native":qm,
            "valid_fraction":np.minimum(1,valid/total),"covered_fraction":np.minimum(1,coverage/total)}

def cross_stats(arr,weights,tcd,total):
    import numpy as np
    og=arr["snow_ground"];toc=arr["snow_canopy"];qo=arr["ground_quality"];qt=arr["canopy_quality"];flags=arr["quality_flags"]
    # Only documented bits 0..4, and do not read invalid 255 as all flags.
    flag_valid=flags<=31
    shade=flag_valid&((flags&1)!=0)
    joint=(og<=100)&(toc<=100)&(qo<=3)&(qt<=3)
    strict=joint&(qo<=1)&(qt<=1)
    delta=og.astype(float)-toc.astype(float)
    def area(mask):
        return float(weights[mask].sum())
    def mean(x,mask):
        mask=mask&np.isfinite(x);a=area(mask)
        return float(np.sum(x[mask]*weights[mask])/a) if a else None
    def pct(a,b):
        return 100*a/b if b else None
    rows=[]
    tmean=tcd["mean"];trange=tcd["range"];known=np.isfinite(tmean)
    for label,lo,hi in (("open",0,10),("mixed",10,40),("forested",40,90),("dense",90,101),("unknown",None,None)):
        density=(~known) if lo is None else known&(tmean>=lo)&(tmean<hi)
        for sl,sm in (("hillshade",shade),("no_hillshade",flag_valid&(~shade)),("flag_unknown",~flag_valid)):
            for hl,hm in (("range_lt40",np.isfinite(trange)&(trange<40)),("range_ge40",np.isfinite(trange)&(trange>=40)),("range_unknown",~np.isfinite(trange))):
                m=density&sm&hm;a=area(m)
                if not a:
                    continue
                j=area(m&joint);st=area(m&strict)
                rows.append({"tcd_stratum":label,"shade":sl,"heterogeneity":hl,"area_m2":a,
                    "area_pct_domain":pct(a,total),"joint_qa03_area_m2":j,"joint_qa01_area_m2":st,
                    "joint_qa03_pct_stratum":pct(j,a),"joint_qa01_pct_stratum":pct(st,a),
                    "qa_survival_pct":pct(st,j),"og_minus_toc_pp_qa03":mean(delta,m&joint),
                    "og_minus_toc_pp_qa01":mean(delta,m&strict),
                    "og_only_strict_area_m2":area(m&(og<=100)&(qo<=1)&(~((toc<=100)&(qt<=1)))),
                    "toc_only_strict_area_m2":area(m&(toc<=100)&(qt<=1)&(~((og<=100)&(qo<=1)))),
                    "tcd_mean_pct":mean(tmean,m),"tcd_std_pct":mean(tcd["std"],m),
                    "tcd_range_pp":mean(trange,m),"confidence_mean_native_on_tree_support":mean(tcd["confidence_mean_native"],m),
                    "cld_raw_code_area_m2":hist(arr["cloud"][m],weights[m]),
                    "qaflags_raw_code_area_m2":hist(flags[m],weights[m]),
                    "documented_flag_area_m2":{str(bit):area(m&flag_valid&((flags&(1<<bit))!=0)) for bit in range(5)}})
    if not math.isclose(sum(r["area_m2"] for r in rows),float(weights.sum()),rel_tol=1e-8,abs_tol=1e-4):
        raise ValueError("strata do not partition area")
    return {"domain_area_m2":total,"fsc_intersection_area_m2":float(weights.sum()),
            "tcd_full_support_area_m2":area(known),"joint_qa03_area_m2":area(joint),
            "joint_qa01_area_m2":area(strict),"strata":rows,
            "raw_cld_code_area_m2":hist(arr["cloud"],weights),"ledger_eligible":False}

def run(fmanifest,tmanifest,site,date,extra_diagnostic=None):
    import numpy as np
    import rasterio
    from shapely import bounds,union_all
    from rasterio.windows import transform as win_transform
    allowed_dates=("2026-12-05","2026-12-10","2026-12-12") if fmanifest.get("schema")=="geo-obs-observability-holdout/0.1" else ("2026-12-07","2026-12-15")
    if site not in ROUTE or date not in allowed_dates:
        raise ValueError("invalid fixed site/date")
    samples=[x for x in fmanifest["samples"] if x["tile"]==ROUTE[site] and x["date"]==date]
    if len(samples)!=1 or tmanifest["reference_year"]!=2024 or tmanifest["version"]!="V01_R00":
        raise ValueError("ambiguous frozen source")
    sample=samples[0];g,source=load_boundary(site);http=HTTP();client=s3_client("official_default")
    if client is None:
        raise ValueError("missing S3 credentials")
    report={"schema":"geo-obs-fsc-tcd-join/0.1","executed_utc":now(),"commit":os.getenv("GITHUB_SHA"),
            "site":site,"date":date,"sample":sample,"geometry":source,"ledger_eligible":False,
            "observation_class":"satellite_diagnostic_sample","is_synthetic":False,
            "attribution":"European Union Copernicus Land Monitoring Service (CLMS), accessed through CDSE",
            "scope":"Internal FSC correction and QA sensitivity; not independent validation. Full FSC pixel TCD support; station fractional area weights. CLD native codes retained. No DEM attribution.",
            "assets":{}}
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),ExitStack() as stack:
        fds={};assets={}
        inventory=(list_nodes(http,sample["id"]),product_s3path(http,sample["id"],sample["name"]))
        for role in ROLES_FSC:
            ds,a,p=read_ds(stack,http,client,sample,role,ROLES["FSC"][role],inventory)
            fds[role]=ds;assets[role]=a;report["assets"][role]={"path":p,"product_id":sample["id"]}
        base=fds["snow_ground"]
        if any(not same_grid(base,d) for d in fds.values()):
            raise ValueError("FSC grid mismatch")
        w,weights=area_weights(g,base,resolution=20)
        if w is None or not math.isclose(float(weights.sum()),float(g.area),rel_tol=1e-8,abs_tol=.001):
            raise ValueError("primary FSC footprint incomplete")
        rr,cc=np.where(weights>0); tw=win_transform(w,base.transform)
        # Native FSC arrays are read once and only positive station-support pixels used.
        full={role:d.read(1,window=w) for role,d in fds.items()}
        arr={role:v[rr,cc] for role,v in full.items()};ww=weights[rr,cc]
        fhash={role:{site:sha(v.tobytes())} for role,v in full.items()}
        for role,a in assets.items():
            report["assets"][role]["transfer_evidence"]=a.transfer_evidence(fhash[role])
        # Entire FSC pixel support, including cells just outside the station.
        envelope=pixel_polys(tw,np.array([rr.min(),rr.min(),rr.max(),rr.max()]),np.array([cc.min(),cc.max(),cc.min(),cc.max()]))
        from shapely.geometry import box
        from shapely import segmentize,transform
        from pyproj import Transformer
        eb=bounds(union_all(envelope));tr=Transformer.from_crs(32631,3035,always_xy=True)
        bbox=bounds(transform(segmentize(box(*eb),2),tr.transform,interleaved=False))
        bbox=(bbox[0]-20,bbox[1]-20,bbox[2]+20,bbox[3]+20)
        tds={};tassets={}
        for tile,extent in TILES.items():
            if bbox[2]<=extent[0] or bbox[0]>=extent[2] or bbox[3]<=extent[1] or bbox[1]>=extent[3]:
                continue
            pair=tmanifest["tiles"][tile];pairds={}
            for role,s in pair.items():
                key=tile+"_"+role
                ds,a,p=read_ds(stack,http,client,s,key)
                if ds.crs is None or ds.crs.to_epsg()!=3035 or ds.res!=(10.,10.) or tuple(ds.bounds)!=extent:
                    raise ValueError("TCD grid mismatch")
                pairds[role]=ds;tassets[key]=(a,tile,role);report["assets"][key]={"path":p,"product_id":s["id"],"product_name":s["name"]}
            if not same_grid(pairds["density"],pairds["confidence"]):
                raise ValueError("TCD confidence grid mismatch")
            tds[tile]=(pairds["density"],pairds["confidence"])
        if not tds:
            raise ValueError("no TCD tile")
        d,q,occ,t,mreceipt=mosaic(bbox,tds);report["tcd_mosaic_windows"]=mreceipt
        for key,(a,tile,role) in tassets.items():
            report["assets"][key]["transfer_evidence"]=a.transfer_evidence({site:mreceipt[tile][role+"_sha256"]})
        parts=[]
        for i in range(0,len(rr),BATCH):
            polys=transform_polys(pixel_polys(tw,rr[i:i+BATCH],cc[i:i+BATCH]))
            parts.append(aggregate_batch(polys,d,q,occ,t))
        result={key:np.concatenate([p[key] for p in parts]) for key in parts[0]}
        report["diagnostic"]=cross_stats(arr,ww,result,float(g.area))
        if extra_diagnostic is not None:
            report["extra_diagnostic"]=extra_diagnostic(sample,tw,rr,cc,arr,ww,result)
        report["gate"]="COMPLETE_DIAGNOSTIC"
        report["http_bytes_received"]=http.transferred;report["http_requests"]=http.requests
    return report

def self_test():
    import numpy as np
    from affine import Affine
    from shapely.geometry import box
    d=np.array([[0,80],[0,80]],dtype=np.uint8);q=np.array([[253,7],[253,9]],dtype=np.uint8);occ=np.ones(d.shape,dtype=bool)
    t=Affine(10,0,0,0,-10,20)
    r=aggregate_batch(np.array([box(0,0,20,20)]),d,q,occ,t)
    assert r["mean"][0]==40 and r["std"][0]==40 and r["range"][0]==80 and r["confidence_mean_native"][0]==8
    occ[0,0]=False
    assert np.isnan(aggregate_batch(np.array([box(0,0,20,20)]),d,q,occ,t)["mean"][0])
    arr={k:np.array(v,dtype=np.uint8) for k,v in {"snow_ground":[80,90],"snow_canopy":[40,80],"ground_quality":[0,2],"canopy_quality":[0,0],"quality_flags":[0,1],"cloud":[0,0]}.items()}
    tr={"mean":np.array([40.,40.]),"std":np.array([0.,40.]),"range":np.array([0.,80.]),"confidence_mean_native":np.array([8.,8.])}
    a=cross_stats(arr,np.array([100.,300.]),tr,400)
    assert a["joint_qa01_area_m2"]==100 and len(a["strata"])==2 and a["joint_qa03_area_m2"]==400
    assert sum(x["area_m2"] for x in a["strata"])==400
    # Adjacent 10m tile seam: one FSC pixel touches both rasters.
    from rasterio.io import MemoryFile
    with ExitStack() as stack:
        src={}
        for name,x,value in (("left",0,0),("right",10,80)):
            mm=stack.enter_context(MemoryFile())
            dd=stack.enter_context(mm.open(driver="GTiff",height=2,width=1,count=1,dtype="uint8",crs="EPSG:3035",transform=Affine(10,0,x,0,-10,20)))
            dd.write(np.full((2,1),value,dtype=np.uint8),1)
            src[name]=(dd,dd)
        md,mq,mo,mt,_=mosaic((0,0,20,20),src)
        seam=aggregate_batch(np.array([box(0,0,20,20)]),md,mq,mo,mt)
        assert seam["mean"][0]==40 and seam["range"][0]==80
        try:
            mosaic((0,0,20,20),{"left":src["left"],"duplicate":src["left"]})
        except ValueError:
            pass
        else:
            raise AssertionError("overlap accepted")
    from geo_obs_tcd_support import aggregate_tcd
    p=box(500000,4699980,500020,4700000)
    projected=transform_polys(np.array([p]))
    xmin,ymin,xmax,ymax=projected[0].bounds
    tt=Affine(10,0,math.floor(xmin/10)*10-10,0,-10,math.ceil(ymax/10)*10+10)
    vv=np.arange(36,dtype=np.uint8).reshape((6,6))
    v=aggregate_batch(projected,vv,vv,np.ones(vv.shape,dtype=bool),tt)
    ref=aggregate_tcd(p,vv,tt,"EPSG:3035","EPSG:32631")
    assert abs(v["mean"][0]-ref["tcd_mean_pct"])<1e-8
    assert abs(v["std"][0]-ref["tcd_std_pct"])<1e-7
    print("FSC TCD joint diagnostics self-test PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true");p.add_argument("--fsc",type=Path);p.add_argument("--tcd",type=Path)
    p.add_argument("--site");p.add_argument("--date");p.add_argument("--out",type=Path);args=p.parse_args()
    if args.self_test:
        self_test();return 0
    if not all((args.fsc,args.tcd,args.site,args.date,args.out)):
        p.error("fixed manifests, site, date and out required")
    f=args.fsc.read_bytes();t=args.tcd.read_bytes()
    try:
        r=run(json.loads(f),json.loads(t),args.site,args.date)
    except Exception as e:
        r={"schema":"geo-obs-fsc-tcd-join/0.1","site":args.site,"date":args.date,"gate":"ERROR","ledger_eligible":False,**safe_error(e)}
    r["fsc_manifest_sha256"]=sha(f);r["tcd_manifest_sha256"]=sha(t);r["sha256_receipt"]=sha(canonical(r))
    with args.out.open("x",encoding="utf-8") as o:
        json.dump(r,o,indent=2,allow_nan=False);o.write("\n")
    print("FSC TCD join gate="+r["gate"])
    return 0 if r["gate"]=="COMPLETE_DIAGNOSTIC" else 2
if __name__=="__main__":
    raise SystemExit(main())
