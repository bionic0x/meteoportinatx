#!/usr/bin/env python3
"""First bounded SST L4 diagnostic. Explicit authenticated local run only."""
import argparse
import datetime as dt
import hashlib
import json
import logging
import os
from pathlib import Path

from cmems_toolbox_guard import require_toolbox
from geo_obs_marine_phy_wav_probe import dry_gate, outside_repo

DAY="2026-12-18"
VERSION="202611"
BOX=(1.25,38.95,1.80,39.40)
SST="cmems_obs-sst_med_phy_nrt_l4-0.01deg_P1D-m"
ANOM="cmems_obs-sst_med_phy_nrt_l4-0.01deg-anomaly_P1D-m"
MAX_CELLS=5000
MAX_FILE=2*1024*1024
MAX_ESTIMATED_MB=16  # conservative aggregate estimate, not a hard network cap

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def inspect(sst,anom):
    import numpy as np
    import xarray as xr
    dims=("time","latitude","longitude")
    for d,variables in ((sst,("analysed_sst","analysis_error","mask")),(anom,("sst_anomaly",))):
        if any(k not in d.coords for k in dims) or d.sizes["time"]!=1:
            raise ValueError("unexpected coordinate schema")
        if not str(d.time.values[0]).startswith(DAY):
            raise ValueError("different nominal day")
        if d.sizes["latitude"]*d.sizes["longitude"]>MAX_CELLS:
            raise ValueError("subset cell cap")
        for axis,lo,hi in (("longitude",BOX[0],BOX[2]),("latitude",BOX[1],BOX[3])):
            values=np.asarray(d[axis].values)
            if values.ndim!=1 or not values.size or not np.isfinite(values).all() or len(np.unique(values))!=len(values) or values.min()<lo-1e-6 or values.max()>hi+1e-6:
                raise ValueError("coordinates outside requested envelope")
        if any(v not in d or set(d[v].dims)!=set(dims) for v in variables):
            raise ValueError("unexpected variable schema")
    sst,anom=xr.align(sst,anom,join="exact")
    def arr(d,v):
        return d[v].transpose(*dims).values[0]
    t=arr(sst,"analysed_sst")
    e=arr(sst,"analysis_error")
    m=arr(sst,"mask")
    a=arr(anom,"sst_anomaly")
    if sst.analysed_sst.attrs.get("units","").lower() not in ("kelvin","k") or sst.analysis_error.attrs.get("units","").lower() not in ("kelvin","k") or anom.sst_anomaly.attrs.get("units","").lower() not in ("celsius","degrees_c","degree_celsius","degrees_celsius","k","kelvin"):
        raise ValueError("unexpected units; no implicit conversion")
    wet=m==1  # conservative PUM sea-only code; all other flags excluded
    valid=wet & np.isfinite(t) & np.isfinite(e) & (e>=0) & (t>260) & (t<320)
    joint=valid & np.isfinite(a)
    weights=np.broadcast_to(np.cos(np.deg2rad(sst.latitude.values))[:,None],t.shape)
    def mean(x,ok):
        return float(np.average(x[ok],weights=weights[ok])) if ok.any() else None
    return {"nominal_time":str(sst.time.values[0]),"grid_shape":list(t.shape),
            "grid_cells":int(t.size),"sea_mask_cells":int(wet.sum()),
            "sst_valid_cells":int(valid.sum()),"sst_anomaly_joint_valid_cells":int(joint.sum()),
            "sst_valid_fraction_of_sea_pct":float(100*valid.sum()/wet.sum()) if wet.any() else None,
            "mask_histogram":{str(int(x)):int((m==x).sum()) for x in np.unique(m[np.isfinite(m)])},
            "mask_missing_cells":int((~np.isfinite(m)).sum()),
            "sst_mean_c":mean(t-273.15,valid),"mean_analysis_error_k":mean(e,valid),
            "sst_anomaly_mean_k":mean(a,joint),
            "weighting":"cos(latitude) grid centre diagnostic; not exact marine polygon area",
            "status":"DIAGNOSTIC_READ" if joint.any() else "NO_JOINT_VALID_DATA"}

def run(out):
    report={"schema":"geo-obs-cmems-sst-diagnostic/0.1","executed_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
            "observation_class":"satellite_derived_diagnostic","ledger_eligible":False,
            "source_attribution":"E.U. Copernicus Marine Service Information (CMEMS), Marine Data Store, DOI 10.48670/moi-00172",
            "source_catalogue_run":50498846210,"source_catalogue_artifact":17314376413,
            "source_catalogue_sha256":"0d8f0e94512216de7c43165b59018b423fe157120be4009b139283101538a868",
            "dataset_version":VERSION,"day":DAY,"bbox":BOX,"assets":[],"gate":"NOT_PROVEN",
            "license_review":"PENDING_PUBLIC_REDISTRIBUTION_REVIEW",
            "note":"L4 interpolated daily analysis, not a local in-situ temperature; private diagnostic only"}
    user=os.getenv("COPERNICUSMARINE_SERVICE_USERNAME")
    password=os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if not user or not password:
        report["gate"]="MISSING_MARINE_CREDENTIALS"
        return report
    try:
        report["acquisition_client"]=require_toolbox()
        import copernicusmarine
        import xarray as xr
    except (ImportError,ValueError):
        report["gate"]="CLIENT_UNAVAILABLE_OR_WRONG_VERSION"
        return report
    logging.disable(logging.CRITICAL)
    report["dry_runs"]=[]
    budget=MAX_ESTIMATED_MB
    try:
        for dataset,variables,filename in ((SST,["analysed_sst","analysis_error","mask"],"sst.nc"),(ANOM,["sst_anomaly"],"anomaly.nc")):
            kwargs=dict(dataset_id=dataset,dataset_version=VERSION,dataset_part="default",
                username=user,password=password,variables=variables,
                minimum_longitude=BOX[0],minimum_latitude=BOX[1],maximum_longitude=BOX[2],maximum_latitude=BOX[3],
                start_datetime=DAY+"T00:00:00",end_datetime=DAY+"T23:59:59",
                coordinates_selection_method="strict-inside",output_directory=out,output_filename=filename,
                file_format="netcdf",disable_progress_bar=True,overwrite=False)
            estimates=dry_gate(copernicusmarine.subset(**kwargs,dry_run=True),variables,
                               max_file=MAX_FILE,max_transfer=budget)
            report["dry_runs"].append({"dataset_id":dataset,**estimates})
            budget-=estimates["estimated_transfer_mb"]
            response=copernicusmarine.subset(**kwargs)
            path=out/filename
            if not path.is_file() or not 0<path.stat().st_size<=MAX_FILE:
                raise ValueError("output missing or oversized")
            report["assets"].append({"dataset_id":dataset,"filename":filename,"bytes":path.stat().st_size,
                                     "sha256_subset":sha(path.read_bytes()),"sha256_source":None})
            if getattr(response.status,"value",response.status)!="000":
                raise ValueError("download not verified")
        with xr.open_dataset(out/"sst.nc") as s,xr.open_dataset(out/"anomaly.nc") as a:
            report["diagnostic"]=inspect(s,a)
        report["gate"]=report["diagnostic"]["status"]
    except Exception as exc:
        # Never output exception text or authentication details.
        report["error_type"]=type(exc).__name__
        report["gate"]="ERROR"
    return report

def self_test():
    import numpy as np
    import xarray as xr
    coords={"time":[np.datetime64(DAY)],"latitude":[39.1],"longitude":[1.5,1.51,1.52]}
    dims=("time","latitude","longitude")
    s=xr.Dataset({"analysed_sst":(dims,[[[290.,295.,291.]]],{"units":"kelvin"}),
                  "analysis_error":(dims,[[[.5,.4,np.nan]]],{"units":"kelvin"}),
                  "mask":(dims,[[[1,2,1]]])},coords=coords)
    a=xr.Dataset({"sst_anomaly":(dims,[[[1.,2.,3.]]],{"units":"Celsius"})},coords=coords)
    r=inspect(s,a)
    assert r["sea_mask_cells"]==2 and r["sst_valid_cells"]==1 and r["sst_anomaly_joint_valid_cells"]==1
    assert abs(r["sst_mean_c"]-16.85)<1e-9 and r["sst_anomaly_mean_k"]==1
    s["mask"][:]=2
    assert inspect(s,a)["sst_mean_c"] is None
    print("SST synthetic mask/unit/zero-valid regression PASS")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path);parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--authenticated",action="store_true")
    args=parser.parse_args()
    if args.self_test:
        self_test();return 0
    if not args.authenticated or not args.out:
        parser.error("explicit --authenticated and --out required")
    outside_repo(args.out)
    args.out.mkdir(parents=True,exist_ok=False)
    report=run(args.out)
    report["sha256_receipt"]=sha(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (args.out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("SST gate="+report["gate"])
    return 0 if report["gate"]=="DIAGNOSTIC_READ" else 2

if __name__=="__main__":
    raise SystemExit(main())
