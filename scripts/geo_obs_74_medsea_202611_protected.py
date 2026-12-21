"""One explicitly versioned, protected research acquisition; never call from PR CI.

Requires the existing cmems-research environment and explicit owner approval.
Budget is aggregate, not per request. No fallback to a different dataset or version.
All inputs/outputs stay in the private Drive archive; public logs only report stages.
"""
import contextlib
import logging
import os
from pathlib import Path
import tempfile
import numpy as np
import xarray as xr
import geo_obs_62_medsea_protected as m
import geo_obs_73_medsea_layers as diag

TEMP_OLD = "075a205e3f2d526b681611f91ef38848372006a0e54caa867ea7dc7c094351ef"
SAL_OLD = "9dac382e53f8d687cd221084bcb646d87de937d39f27b0506aef617ac78f0e5d"
PREFIX = "geo/runs/medsea-version-202611-20261221"
MAX_TRANSFER_MB = 72
MAX_INDIVIDUAL_TRANSFER_MB = 64
MAX_BYTES = 8*1024*1024


def gate(ok, message):
    if not ok:
        raise ValueError(message)


def preflight(estimates):
    gate(len(estimates)==2,"exact two stream estimates required")
    for e in estimates:
        gate(all(np.isfinite(e[k]) and e[k]>=0 for k in ("estimated_transfer_mb","estimated_file_mb")),"invalid dry-run estimate")
    gate(all(e["estimated_transfer_mb"]<=MAX_INDIVIDUAL_TRANSFER_MB for e in estimates),"individual transfer budget")
    gate(sum(e["estimated_transfer_mb"] for e in estimates)<=MAX_TRANSFER_MB,"aggregate transfer budget")
    gate(sum(e["estimated_file_mb"] for e in estimates)*1024**2<=MAX_BYTES,"aggregate file budget")


def save(store,name,raw):
    digest=m.sha(raw)
    rel=f"{PREFIX}/{digest}-{name}"
    if not store.stat(rel):
        store.put(rel,raw)
    meta=store.stat(rel)
    gate(meta["sha256"]==digest and meta["size"]==len(raw) and store.get(rel)==raw,"private archive readback")
    return digest


def run(stage):
    import copernicusmarine as cm
    m.require_toolbox()
    gate(os.environ.get("ARCHIVE_ENABLED")=="activo","archive not enabled")
    gate(m.sha(os.environ["GDRIVE_FOLDER_ID"].encode())=="59a86f0db2efcca704eaf72d36571ec8ba82f011c7ad23409ab16e251f4cd7fe","different archive")
    store=m.GDriveStore()
    stage[0]="terms"
    gate(m.terms(store,os.environ.get("MEDSEA_TERMS_SHA256"))[0]==m.TERMS_EXPECTED,"terms")
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)
        stage[0]="restore"
        for rel,digest,name in [
            (f"geo/runs/cmems-medsea-profile-only-20261221/{TEMP_OLD}-profile.nc",TEMP_OLD,"old-temp.nc"),
            (f"geo/runs/medsea-so-20261221/{SAL_OLD}-salinity.nc",SAL_OLD,"sal.nc")]:
            raw=store.get(rel)
            gate(0<len(raw)<=MAX_BYTES and m.sha(raw)==digest,"original archive integrity")
            (path/name).write_bytes(raw)
        audit=diag.provenance.audit(path/"old-temp.nc",path/"sal.nc",TEMP_OLD,SAL_OLD)
        with xr.open_dataset(path/"old-temp.nc") as src:
            # Bounds only from the verified original coordinates, with a tiny tolerance
            # far smaller than native spacing; exact output grid checked on restoration.
            eps=1e-6
            common=dict(dataset_version=diag.VERSION,dataset_part="default",
                username=os.environ["COPERNICUSMARINE_SERVICE_USERNAME"],
                password=os.environ["COPERNICUSMARINE_SERVICE_PASSWORD"],
                minimum_longitude=float(src.longitude.min())-eps,maximum_longitude=float(src.longitude.max())+eps,
                minimum_latitude=float(src.latitude.min())-eps,maximum_latitude=float(src.latitude.max())+eps,
                start_datetime=np.datetime_as_string(src.time.values[0],unit="s"),
                end_datetime=np.datetime_as_string(src.time.values[-1],unit="s"),
                coordinates_selection_method="strict-inside",output_directory=path,
                file_format="netcdf",disable_progress_bar=True,overwrite=False)
            depth=dict(minimum_depth=float(src.depth.min()),maximum_depth=float(src.depth.max()))
        req=[]
        for key in ("temperature","native_mld"):
            dataset,var=diag.DATASETS[key]
            req.append(dict(common,dataset_id=dataset,variables=[var],output_filename=key+".nc",**(depth if key=="temperature" else {})))
        stage[0]="dry_run"
        estimates=[m.dry_gate(cm.subset(**kw,dry_run=True),kw["variables"]) for kw in req]
        stage[0]="budget"
        save(store,"preflight.json",m.canon(m.seal(dict(version=diag.VERSION,estimates=estimates,operational=False,
                                                         prior_provenance=audit))))
        preflight(estimates)
        results={}
        size=0
        for key,kw in zip(("temperature","native_mld"),req):
            stage[0]="acquire_"+key
            response=cm.subset(**kw)
            gate(getattr(response.status,"value",response.status)=="000","provider response")
            f=path/kw["output_filename"]
            size+=f.stat().st_size
            gate(0<f.stat().st_size<=MAX_BYTES and size<=MAX_BYTES,"actual aggregate file budget")
            results[key]=dict(sha256=save(store,key+".nc",f.read_bytes()),dataset_id=kw["dataset_id"],
                              requested_version=diag.VERSION,response_version=str(getattr(response,"dataset_version",None)))
        stage[0]="replay"
        out=diag.replay(path/"temperature.nc",path/"sal.nc",results["temperature"]["sha256"],SAL_OLD,
                        path/"native_mld.nc",results["native_mld"]["sha256"])
        out.update(acquisition=results,legacy_temperature=TEMP_OLD,estimates=estimates,
                   same_cycle_verified=False,operational=False,physical_validation=False)
        save(store,"diagnostic.json",m.canon(m.seal(out)))


if __name__=="__main__":
    stage=["init"]
    logging.disable(logging.CRITICAL)
    try:
        with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            run(stage)
    except Exception as exc:
        raise SystemExit("MEDSEA 202611 blocked "+stage[0]+" "+type(exc).__name__) from None
    print("MEDSEA 202611 private replay verified; cycle unresolved")
