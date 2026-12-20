#!/usr/bin/env python3
"""Compare exact native daily files with archived ARCO subsets; private research only."""
import argparse
import contextlib
import datetime as dt
import io
import json
import logging
import math
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
import numpy as np
from archive_store import GDriveStore
from cmems_toolbox_guard import require_toolbox
from geo_obs_cmems_protected import canon,sha,seal
from geo_obs_cmems_sst_probe import SST, ANOM, DAY, VERSION
from geo_obs_cmems_sst_replay import replay

ART=17370339559
ZIP_SHA="d0d2f2f0c861071a48233738b633f51f5e137c9d9fef8acb6003c080b141c357"
STATUS_SHA="4d7039dc7ddc61b01bda9a84e91bc31e4341bc792a10fd5f14b51409d7cb7b60"
RECEIPT_SHA="7a12697e8bca1a9fd57a643b705aef555dcb134fa007847e174d291c984dc344"
SOURCE_PREFIX="geo/runs/cmems-sst-e1b-20261218"
PREFIX="geo/runs/cmems-native-lineage-20261218"
CAP=64*1024*1024
FIELDS={"sst.nc":(SST,("analysed_sst","analysis_error","mask")),"anomaly.nc":(ANOM,("sst_anomaly",))}
def archive(store,name,raw):
    h=sha(raw); rel=f"{PREFIX}/{h}-{name}"
    store.put(rel,raw)
    m=store.stat(rel)
    assert m["sha256"]==h and m["size"]==len(raw) and store.get(rel)==raw
    return {"path":rel,"sha256":h,"bytes":len(raw),"readback_verified":True}
def public_source():
    raw=subprocess.check_output(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],timeout=30)
    assert len(raw)==860 and sha(raw)==ZIP_SHA
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.namelist()==["cmems-protected-status.json"] and z.testzip() is None
        d=json.loads(z.read(z.namelist()[0]))
    assert d.pop("sha256_receipt")==STATUS_SHA==sha(canon(d))
    assert d["gate"]=="REAL_AUTHENTICATED_SUBSETS_PRIVATE_READBACK" and d["authentication"]=="VERIFIED"
    assert d["private_receipt"]["sha256"]==RECEIPT_SHA and len(d["assets"])==2
    return d
def restore(store,root,source):
    for name,row in [("receipt.json",source["private_receipt"])]+[(n,next(x for x in source["assets"] if x["dataset_id"]==d[0])) for n,d in FIELDS.items()]:
        assert row["path"]==f"{SOURCE_PREFIX}/{row['sha256']}-{name}"
        raw=store.get(row["path"])
        assert len(raw)==row["bytes"] and sha(raw)==row["sha256"]
        (root/name).write_bytes(raw)
    replay(root,RECEIPT_SHA)
def timestamp(v):
    return dt.datetime.strptime(v,"%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
def temporal(attrs,name):
    if name=="sst.nc":
        start,end=timestamp(attrs["time_coverage_start"]),timestamp(attrs["time_coverage_end"])
        assert (start,end)==(timestamp(attrs["start_time"]),timestamp(attrs["stop_time"]))
    else:
        start=dt.datetime.fromisoformat(attrs["start_date"]+"T"+attrs["start_time"]+"+00:00")
        end=dt.datetime.fromisoformat(attrs["stop_date"]+"T"+attrs["stop_time"]+"+00:00")
    created=timestamp(attrs["date_created"])
    nominal=dt.datetime.fromisoformat(DAY+"T00:00:00+00:00")
    return {"start":start.isoformat(),"end":end.isoformat(),"created":created.isoformat(),"coherent":start<=nominal<=end<=created and end-start<=dt.timedelta(days=1),"uuid":attrs.get("uuid")}
def compare(native,arco,name):
    # The original GHRSST daily files use lat/lon; ARCO uses latitude/longitude.
    # Accept only an unambiguous original coordinate pair, never interpolate.
    if {"lat","lon"} <= set(native.coords) and not {"latitude","longitude"} & set(native.variables):
        if native["lat"].dims!=("lat",) or native["lon"].dims!=("lon",):
            raise ValueError("unexpected native coordinate dimensions")
        if native["lat"].attrs.get("units")!="degrees_north" or native["lon"].attrs.get("units")!="degrees_east":
            raise ValueError("unexpected native coordinate units")
        native=native.rename({"lat":"latitude","lon":"longitude"})
    elif not {"latitude","longitude"} <= set(native.coords) or {"lat","lon"} & set(native.variables):
        raise ValueError("ambiguous native coordinate schema")
    if native.sizes["time"]!=1 or arco.sizes["time"]!=1 or str(native.time.values[0])[:10]!=DAY or str(arco.time.values[0])[:10]!=DAY:
        raise ValueError("unexpected daily time axis")
    # Match native centers, no interpolation; require unique and exact within encoding tolerance.
    for axis in ("latitude","longitude"):
        a=np.asarray(native[axis].values,dtype=float); b=np.asarray(arco[axis].values,dtype=float)
        if a.ndim!=1 or b.ndim!=1 or not np.isfinite(a).all() or len(np.unique(a))!=len(a):
            raise ValueError("native coordinate schema")
        idx=np.array([np.argmin(np.abs(a-x)) for x in b])
        if len(set(idx.tolist()))!=len(b) or np.max(np.abs(a[idx]-b))>1e-5:
            raise ValueError("native coordinate mismatch")
        native=native.isel({axis:idx})
    result={}
    dims=("time","latitude","longitude")
    for v in FIELDS[name][1]:
        a=native[v]; b=arco[v]
        if set(a.dims)!=set(dims) or set(b.dims)!=set(dims) or a.attrs.get("units","").lower()!=b.attrs.get("units","").lower():
            raise ValueError("variable identity")
        x=a.transpose(*dims).values.astype(float); y=b.transpose(*dims).values.astype(float)
        valid=np.isfinite(x)&np.isfinite(y)
        unequal=int(np.count_nonzero(np.isfinite(x)!=np.isfinite(y)))
        delta=np.abs(x[valid]-y[valid])
        # Exact mask or decoded value tolerance below 0.01 K packing quantum.
        tol=0 if v=="mask" else 1e-4
        result[v]={"cells":int(x.size),"common_finite":int(valid.sum()),"validity_mismatch":unequal,"max_abs_difference":float(delta.max()) if delta.size else None,"different_cells":int((delta>tol).sum()),"tolerance":tol,"match":bool(valid.any() and unequal==0 and not (delta>tol).any())}
    return {"native_time":str(native.time.values[0]),"arco_time":str(arco.time.values[0]),"native_temporal":temporal(native.attrs,name),"arco_global_temporal":temporal(arco.attrs,name),"variables":result,"all_match":all(x["match"] for x in result.values())}
def code(response):
    return getattr(response.status,"value",response.status)
def selection(response,ds):
    if code(response)!="001" or response.number_of_files_to_download!=1 or len(response.files)!=1:
        raise ValueError("not exactly one daily native file")
    f=response.files[0]
    prefix=f"https://s3.waw3-1.cloudferro.com/mdl-native-06/native/SST_MED_PHY_L4_NRT_010_004/{ds}_{VERSION}/"
    if not f.https_url.startswith(prefix) or "/" in f.filename or not f.filename.endswith(".nc") or "20261218" not in f.filename:
        raise ValueError("native file identity")
    size=f.file_size
    if not isinstance(size,(float,int)) or not math.isfinite(size) or size<=0:
        raise ValueError("unknown file size")
    return {"filename":f.filename,"https_url":f.https_url,"s3_url":f.s3_url,"estimated_mb":size,"etag":f.etag,"last_modified":str(f.last_modified_datetime)}
def run():
    report={"schema":"geo-obs61-cmems-native-lineage/1","original_arco_status_sha256":STATUS_SHA,"original_arco_receipt_sha256":RECEIPT_SHA,"status":"PARTIAL_OR_BLOCKED","authentication":"NOT_TESTED","archive_preflight":"NOT_TESTED","native_file_budget_bytes":CAP,"streams":{},"physical_validation":False,"ledger_eligible":False,"operational":False,"public_redistribution":False}
    u=os.getenv("COPERNICUSMARINE_SERVICE_USERNAME"); pw=os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if not u or not pw:report["authentication"]="MISSING";return report
    logging.disable(logging.CRITICAL)
    with open(os.devnull,"w") as sink,contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
        try:
            report["acquisition_client"]=require_toolbox()
            import copernicusmarine as cm
            import xarray as xr
            if cm.login(username=u,password=pw,check_credentials_valid=True) is not True:
                report["authentication"]="REJECTED";return report
            report["authentication"]="VERIFIED"
            if os.getenv("ARCHIVE_ENABLED")!="activo":raise PermissionError("archive disabled")
            store=GDriveStore(); q=store.quota()
            if q is None or (q.get("libre_bytes") is not None and q["libre_bytes"]<CAP+16*1024*1024):raise ValueError("archive quota")
            report["archive_preflight"]="VERIFIED"
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);restore(store,root,public_source())
                report["arco_restore"]="VERIFIED"
                remaining=CAP
                for name,(ds,_) in FIELDS.items():
                    row={"dataset":ds,"status":"BLOCKED"}
                    report["streams"][name]=row
                    try:
                        dest=root/("native-"+name);dest.mkdir()
                        kw=dict(dataset_id=ds,dataset_version=VERSION,dataset_part="default",username=u,password=pw,output_directory=dest,no_directories=True,overwrite=False,max_concurrent_requests=1,disable_progress_bar=True)
                        dry=cm.get(**kw,filter="*20261218*.nc",dry_run=True)
                        pick=selection(dry,ds)
                        row["dry_selection"]={k:v for k,v in pick.items() if k not in ("https_url","s3_url")}
                        estimate=math.ceil(pick["estimated_mb"]*1e6)
                        # Conservative 1 MiB margin for rounded provider estimate; no quota changes.
                        if estimate+1024*1024>remaining:
                            row["status"]="NATIVE_FILE_BUDGET_BLOCKED";continue
                        remaining-=estimate+1024*1024
                        listing=dest/"selected.txt"
                        listing.write_text(pick["s3_url"]+"\n")
                        actual=cm.get(**kw,file_list=listing)
                        if code(actual)!="000" or len(actual.files)!=1 or actual.files[0].s3_url!=pick["s3_url"] or actual.files[0].etag!=pick["etag"]:
                            raise ValueError("native download identity")
                        file=dest/pick["filename"]
                        if not file.is_file() or file.is_symlink() or not 0<file.stat().st_size<=estimate+1024*1024:
                            raise ValueError("native file size")
                        row["native_original"]=archive(store,pick["filename"],file.read_bytes())
                        with xr.open_dataset(file) as native,xr.open_dataset(root/name) as arco:
                            detail=compare(native,arco,name)
                        private=seal({"schema":"geo-obs61-native-compare/1","source":pick,"comparison":detail,"source_arco_receipt_sha256":RECEIPT_SHA,"physical_validation":False})
                        row["comparison_receipt"]=archive(store,name+".comparison.json",canon(private))
                        row["native_global_time_coherent"]=detail["native_temporal"]["coherent"]
                        row["all_cells_match"]=detail["all_match"]
                        row["status"]="NATIVE_PARITY_VERIFIED" if row["native_global_time_coherent"] and row["all_cells_match"] else "NATIVE_PARITY_HOLD"
                    except Exception as e:
                        row["error_type"]=type(e).__name__
                if len(report["streams"])==2 and all(x["status"]=="NATIVE_PARITY_VERIFIED" for x in report["streams"].values()):
                    report["status"]="NATIVE_TEMPORAL_PARITY_VERIFIED"
        except Exception as e:
            report["error_type"]=type(e).__name__
    return report
def selftest():
    import xarray as xr
    coords={"time":[np.datetime64(DAY)],"latitude":[39.1,39.2],"longitude":[1.5,1.6]}
    attrs={"time_coverage_start":"20261217T190000Z","time_coverage_end":"20261218T070000Z","start_time":"20261217T190000Z","stop_time":"20261218T070000Z","date_created":"20261218T125626Z"}
    a=np.full((1,2,2),290.)
    ds=xr.Dataset({"analysed_sst":(("time","latitude","longitude"),a,{"units":"kelvin"}),"analysis_error":(("time","latitude","longitude"),a*0,{"units":"kelvin"}),"mask":(("time","latitude","longitude"),a*0+1,{"units":"1"})},coords=coords,attrs=attrs)
    native=ds.rename({"latitude":"lat","longitude":"lon"})
    native["lat"].attrs["units"]="degrees_north"
    native["lon"].attrs["units"]="degrees_east"
    other=ds.copy(deep=True);other.attrs={k:v.replace("202612","202611") for k,v in attrs.items()}
    result=compare(native,other,"sst.nc")
    assert result["all_match"] and result["native_temporal"]["coherent"] and not result["arco_global_temporal"]["coherent"]
    other["analysed_sst"].values[0,0,0]+=0.01
    assert not compare(native,other,"sst.nc")["all_match"]
    try:
        compare(native.assign_coords(latitude=("lat",native.lat.values)),other,"sst.nc")
    except ValueError:
        pass
    else:
        raise AssertionError("ambiguous native coordinate aliases admitted")
    print("Native temporal parity synthetic tests PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:require_toolbox();selftest();public_source()
    else:
        if not a.out:p.error("--out required")
        d=seal(run())
        with a.out.open("xb") as f:f.write(canon(d))
        print("CMEMS native lineage "+d["status"])
        raise SystemExit(0 if d["status"]=="NATIVE_TEMPORAL_PARITY_VERIFIED" else 2)
