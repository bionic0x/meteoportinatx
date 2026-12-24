"""Offline SST provenance and common-pixel diagnostics for the frozen DANA subset.
No correction of provider metadata, no operational or causal claims.
"""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

PIN=(9761990,"747e37a234b20c74116f1d62006f49a269024b782a7a1e55ed43747d76552a60")
UTC=timezone.utc

def clocks(seconds,units,calendar,start,end):
    if units!="seconds since 1981-01-01" or calendar!="Gregorian":
        raise ValueError("unexpected time encoding")
    times=[datetime(1981,1,1,tzinfo=UTC)+timedelta(seconds=int(v)) for v in seconds]
    expected=[datetime(2026,10,17,tzinfo=UTC)+timedelta(days=i) for i in range(5)]
    if times!=expected:raise ValueError("unexpected coordinate dates")
    a,b=[datetime.strptime(v,"%Y%m%dT%H%M%SZ").replace(tzinfo=UTC) for v in (start,end)]
    if not a<b:raise ValueError("invalid global interval")
    return {"coordinate_times_utc":[t.isoformat() for t in times],
            "global_coverage_start":a.isoformat(),"global_coverage_end":b.isoformat(),
            "global_coverage_disjoint":b<times[0] or a>times[-1],
            "source_daily_files_verified":False,"date_provenance_verified":False}

def replay(path):
    import h5py
    import numpy as np
    raw=path.read_bytes()
    if (len(raw),sha256(raw).hexdigest())!=PIN:raise ValueError("SST subset identity")
    with h5py.File(path) as d:
        t=d["time"]
        clock=clocks(t[:],t.attrs["units"],t.attrs["calendar"],d.attrs["time_coverage_start"],d.attrs["time_coverage_end"])
        if not clock["global_coverage_disjoint"]:raise ValueError("expected provenance conflict missing")
        s=d["analysed_sst"];e=d["analysis_error"];m=d["mask"]
        if s.shape!=e.shape or s.shape!=m.shape or s.shape!=(5,540,600):raise ValueError("grid shape")
        if s.attrs["standard_name"]!="sea_surface_foundation_temperature" or s.attrs["units"]!="kelvin" or e.attrs["units"]!="kelvin":raise ValueError("physical variables")
        if float(s.attrs["scale_factor"][0])!=.01 or abs(float(s.attrs["add_offset"][0])-273.15)>1e-4 or float(e.attrs["scale_factor"][0])!=.01 or float(e.attrs["add_offset"][0])!=0:raise ValueError("packing")
        a=s[:];err=e[:];mask=m[:]
        lat=np.radians(d["latitude"][:].astype(float))[:,None]
        lon=np.radians(d["longitude"][:].astype(float))[None,:]
        if not np.all(np.diff(lat[:,0])>0) or not np.all(np.diff(lon[0])>0):raise ValueError("coordinate order")
        y,x=np.radians([39.11,1.52])
        q=np.sin((lat-y)/2)**2+np.cos(lat)*np.cos(y)*np.sin((lon-x)/2)**2
        dist=6371*2*np.arcsin(np.sqrt(np.clip(q,0,1)))
        valid=np.all((a>=-300)&(a<=4500)&(err>=0)&(err<=10000)&(mask==1),axis=0)
        rows={}
        for radius in (10,30,60,120):
            sel=valid&(dist<=radius)
            if not np.any(sel):raise ValueError("empty common support")
            values=a[:,sel]*.01+float(s.attrs["add_offset"][0])-273.15
            sd=err[:,sel]*.01
            delta=values[3]-values[1]
            weights=np.broadcast_to(np.cos(lat),sel.shape)[sel]
            rows[str(radius)]={"common_pixels":int(sel.sum()),
                "mean_sst_c":[float(v) for v in values.mean(axis=1)],
                "mean_analysis_error_k":[float(v) for v in sd.mean(axis=1)],
                "delta_18_to_20_mean_c":float(delta.mean()),
                "delta_area_weighted_c":float(np.average(delta,weights=weights)),
                "delta_quantiles_c":[float(v) for v in np.percentile(delta,[5,50,95])],
                "cooling_fraction":float(np.mean(delta<0)),
                "cooling_gt_1c_fraction":float(np.mean(delta<-1))}
        metadata={k:str(d.attrs[k]) for k in ("id","title","date_created","uuid","copernicusmarine_version")}
    return {"schema":"sat-dana-sst-provenance/1","original_sha256":PIN[1],"clock":clock,"metadata":metadata,
            "radii_km":rows,"common_mask":"sea=1, valid packed SST and analysis error on all five dates",
            "analysis_error_is_pixel_sd_not_mean_ci":True,"operational":False,
            "note":"Coordinate-labelled diagnostic only. Global attributes conflict with coordinate dates. Verify original native daily files and their pixel values before physical attribution. No independence of adjacent pixels assumed."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=replay(a.original)
    with a.out.open("x",encoding="utf-8") as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write("\n")
