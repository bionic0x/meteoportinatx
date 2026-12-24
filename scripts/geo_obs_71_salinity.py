"""One private salinity acquisition. No alert, forecast or ledger integration."""
import contextlib
import logging
import os
from pathlib import Path
import sys
import tempfile
import numpy as np
import gsw
import xarray as xr
import geo_obs_62_medsea_protected as m

PREFIX = "geo/runs/medsea-so-20261221"
TEMP = "075a205e3f2d526b681611f91ef38848372006a0e54caa867ea7dc7c094351ef"
DATASET = "cmems_mod_med_phy-sal_anfc_4.2km_P1D-m"
DIMS = ("time","depth","latitude","longitude")


def check(ok):
    if not ok:
        raise ValueError("invalid contract")


def crossing(z, density):
    at10 = np.interp(10, z, density)
    threshold = at10 + .03
    hits = np.flatnonzero((z > 10) & (density >= threshold))
    if not hits.size:
        return np.nan
    i = hits[0]
    prev = max(10., z[i-1])
    return np.interp(threshold, [np.interp(prev,z,density),density[i]], [prev,z[i]])


def diagnose(t, s):
    t,s = xr.align(t.transpose(*DIMS),s.transpose(*DIMS),join="exact")
    z = t.depth.values
    check(len(z)==24 and np.all(np.diff(z)>0) and z[0]<10 and z[-1]>97)
    mask = (np.isfinite(t.values)&np.isfinite(s.values)).all(axis=(0,1))
    check(mask.any())
    lat,lon = np.meshgrid(t.latitude.values,t.longitude.values,indexing="ij")
    lat,lon = lat[mask],lon[mask]
    weights = np.cos(np.radians(lat))
    p = gsw.p_from_z(-z[:,None],lat)
    rows=[]
    for i in range(len(t.time)):
        pt,sp=t.values[i][:,mask],s.values[i][:,mask]
        check(np.all((sp>0)&(sp<45)) and np.all((pt>-3)&(pt<45)))
        sa=gsw.SA_from_SP(sp,p,lon,lat)
        ct=gsw.CT_from_pt(sa,pt)
        sigma=gsw.sigma0(sa,ct)
        check(np.isfinite(sigma).all())
        mixed=np.array([crossing(z,v) for v in sigma.T])
        valid=np.isfinite(mixed)
        # Approximate integral over measured centre span only, referenced to CT=0.
        q=gsw.rho(sa,ct,p)*3991.86795711963*ct
        heat=((q[1:]+q[:-1])*.5*np.diff(z)[:,None]).sum(axis=0)
        avg=lambda v: np.average(v,axis=-1,weights=weights).tolist()
        rows.append(dict(time=str(t.time.values[i]),so=avg(sp),sigma0=avg(sigma),
                         mld_crossings=int(valid.sum()),no_crossing=int((~valid).sum()),
                         mld_mean_m=float(np.average(mixed[valid],weights=weights[valid])) if valid.any() else None,
                         approx_potential_enthalpy_J_m2=avg(heat)))
    return dict(cells=int(mask.sum()),depth_m=z.tolist(),series=rows,physical_validation=False,
                operational=False,gsw=gsw.__version__,forecast_class="UNRESOLVED",
                method="SP assumed PSS78, TEOS-10, sigma0 +0.03 from 10 m, first crossing; centre trapezoids CT ref 0")


def save(store,name,data):
    digest=m.sha(data)
    path=f"{PREFIX}/{digest}-{name}"
    if not store.stat(path):
        store.put(path,data)
    check(store.get(path)==data)
    return digest


def run(stage):
    stage[0]="contract"
    m.require_toolbox()
    spec=m.source()
    d=spec["streams"]["profile"]
    check(os.environ["ARCHIVE_ENABLED"]=="activo")
    check(m.sha(os.environ["GDRIVE_FOLDER_ID"].encode())=="59a86f0db2efcca704eaf72d36571ec8ba82f011c7ad23409ab16e251f4cd7fe")
    store=m.GDriveStore()
    stage[0]="terms"
    check(m.terms(store,os.environ["MEDSEA_TERMS_SHA256"])[0]==m.TERMS_EXPECTED)
    stage[0]="restore"
    raw=store.get(f"geo/runs/cmems-medsea-profile-only-20261221/{TEMP}-profile.nc")
    check(m.sha(raw)==TEMP)
    import copernicusmarine as cm
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)
        (path/"temp.nc").write_bytes(raw)
        kw=dict(dataset_id=DATASET,dataset_part="default",variables=["so"],
                username=os.environ["COPERNICUSMARINE_SERVICE_USERNAME"],
                password=os.environ["COPERNICUSMARINE_SERVICE_PASSWORD"],
                minimum_longitude=spec["bbox"][0],minimum_latitude=spec["bbox"][1],
                maximum_longitude=spec["bbox"][2],maximum_latitude=spec["bbox"][3],
                start_datetime=spec["start"],end_datetime=spec["end"],
                coordinates_selection_method="strict-inside",output_directory=path,
                output_filename="salinity.nc",file_format="netcdf",disable_progress_bar=True,
                overwrite=False,**m.depth_bounds(d))
        stage[0]="dry_run"
        dry=cm.subset(**kw,dry_run=True)
        stage[0]="budget"
        est=m.dry_gate(dry,["so"])
        check(est["estimated_transfer_mb"]<=64 and est["estimated_file_mb"]*1024**2<=m.MAX_FILE)
        stage[0]="acquire"
        response=cm.subset(**kw)
        check(getattr(response.status,"value",response.status)=="000")
        file=path/"salinity.nc"
        check(0<file.stat().st_size<=m.MAX_FILE)
        stage[0]="archive"
        digest=save(store,"salinity.nc",file.read_bytes())
        stage[0]="decode"
        with xr.open_dataset(path/"temp.nc") as t,xr.open_dataset(file) as s:
            check(s.so.attrs.get("standard_name") in ("sea_water_salinity","sea_water_practical_salinity"))
            check(s.so.attrs.get("units","").lower() in ("1e-3","psu","1","0.001","1e-03"))
            result=diagnose(t.thetao,s.so)
            result.update(temperature=TEMP,salinity=digest,dataset=DATASET,estimated=est,
                          terms=m.TERMS_EXPECTED,units=s.so.attrs["units"],
                          version=str(getattr(response,"dataset_version",None)),source=s.attrs.get("source",""))
        stage[0]="readback"
        save(store,"diagnostic.json",m.canon(m.seal(result)))


if __name__=="__main__":
    if "--test" in sys.argv:
        z=np.linspace(1,98,24)
        check(abs(crossing(z,z*.001)-40)<1e-6 and np.isnan(crossing(z,z*0)))
        arr=xr.DataArray(np.ones((1,24,1,1)),dims=DIMS,coords=dict(depth=z,latitude=[39.],longitude=[1.],time=[0]))
        check(diagnose(arr*17,arr*38)["cells"]==1)
        try:
            diagnose(arr*17,arr.assign_coords(depth=z+1)*38)
        except ValueError:
            pass
        else:
            raise AssertionError("different depths")
    else:
        stage=["init"]
        logging.disable(logging.CRITICAL)
        try:
            with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                run(stage)
        except Exception as exc:
            raise SystemExit("MEDSEA blocked "+stage[0]+" "+type(exc).__name__) from None
        print("MEDSEA paired private readback verified")
