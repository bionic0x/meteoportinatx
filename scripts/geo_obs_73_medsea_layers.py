"""Research-only MEDSEA version migration and vertical diagnostics.

No network, no credentials, no publishing. Original SHA-256 files supplied by caller.
No inference of a common analysis cycle from matching valid times or version labels.
"""
import numpy as np
import xarray as xr
import geo_obs_72_pair_provenance as provenance

VERSION = "202611"
DATASETS = {"temperature": ("cmems_mod_med_phy-temp_anfc_4.2km_P1D-m", "thetao"),
            "salinity": ("cmems_mod_med_phy-sal_anfc_4.2km_P1D-m", "so"),
            "native_mld": ("cmems_mod_med_phy-mld_anfc_4.2km_P1D-m", "mlotst")}
DIMS = ("time", "depth", "latitude", "longitude")
SURFACE_DIMS = ("time", "latitude", "longitude")
CP0 = 3991.86795711963
# MEDSEA PUM issue 2.5 (2025-11), section II.3, p.14: 0.01 kg/m3 at 10 m.
# EAS11/202611 criterion still requires release-specific confirmation.
MLD_THRESHOLDS = (.01, .02, .03, .05)
MLD_STANDARD_NAME = 'ocean_mixed_layer_thickness_defined_by_sigma_theta'


def bounded_layer(z, q, lo, hi):
    """Integral on exact bounded support, interpolating boundaries only."""
    z, q = np.asarray(z, float), np.asarray(q, float)
    if z.ndim != 1 or q.shape != z.shape or not np.isfinite(z).all() or not np.isfinite(q).all() or not np.all(np.diff(z)>0):
        raise ValueError("invalid vertical support")
    if not z[0] <= lo < hi <= z[-1]:
        return None
    x = np.r_[lo, z[(z>lo)&(z<hi)], hi]
    y = np.interp(x, z, q)
    return float(np.sum(np.diff(x)*(y[:-1]+y[1:])*.5))


def mld(z, sigma, threshold):
    """First density crossing relative to 10 m; missing crossing is censored."""
    if not (z[0] <= 10 < z[-1]) or not np.isfinite(sigma).all() or threshold<=0:
        return np.nan
    target = np.interp(10, z, sigma) + threshold
    idx = np.flatnonzero((z>10)&(sigma>=target))
    if not idx.size:
        return np.nan
    i = idx[0]
    prev = max(10., z[i-1])
    v = np.interp(prev,z,sigma)
    return float(prev+(target-v)*(z[i]-prev)/(sigma[i]-v))


def weighted_metrics(calc, native, weights):
    calc,native,weights = map(lambda a:np.asarray(a,float),(calc,native,weights))
    if calc.shape!=native.shape or weights.shape!=calc.shape or np.any(~np.isfinite(weights)) or np.any(weights<=0):
        raise ValueError("invalid support or weights")
    valid=np.isfinite(calc)&np.isfinite(native)&(native>=0)
    if not valid.any():
        return dict(n=0,bias_m=None,mae_m=None,rmse_m=None)
    d=calc[valid]-native[valid]
    avg=lambda v:float(np.average(v,weights=weights[valid]))
    return dict(n=int(valid.sum()),bias_m=avg(d),mae_m=avg(abs(d)),rmse_m=float(np.sqrt(avg(d*d))))


def diagnose(t, s, native=None):
    """TEOS-10 at native cells before averaging. Private research outputs only."""
    import gsw
    t,s=xr.align(t.transpose(*DIMS),s.transpose(*DIMS),join="exact")
    z=np.asarray(t.depth.values,float)
    if len(z)<2 or z[0]>10 or z[-1]<50 or not np.all(np.diff(z)>0):
        raise ValueError("invalid depth grid")
    if native is not None:
        native=native.transpose(*SURFACE_DIMS)
        _,native=xr.align(t.isel(depth=0,drop=True),native,join="exact")
        if native.attrs.get("units")!="m" or native.attrs.get("standard_name")!=MLD_STANDARD_NAME:
            raise ValueError("native MLD unit or standard_name mismatch")
    lat,lon=np.meshgrid(t.latitude.values,t.longitude.values,indexing="ij")
    rows=[]
    for i in range(len(t.time)):
        a,b=t.values[i],s.values[i]
        mask=(np.isfinite(a)&np.isfinite(b)&(a>-3)&(a<45)&(b>0)&(b<45)).all(axis=0)
        if not mask.any():
            rows.append(dict(time=str(t.time.values[i]),cells=0,status="NO_COMMON_SUPPORT"))
            continue
        la,lo=lat[mask],lon[mask]
        w=np.cos(np.deg2rad(la))
        if np.any(w<=0):
            raise ValueError("invalid latitude weights")
        p=gsw.p_from_z(-z[:,None],la)
        sa=gsw.SA_from_SP(b[:,mask],p,lo,la)
        ct=gsw.CT_from_pt(sa,a[:,mask])
        sigma=gsw.sigma0(sa,ct)
        n2,pm=gsw.Nsquared(sa,ct,p,lat=la,axis=0)
        q=gsw.rho(sa,ct,p)*CP0*ct
        if not all(np.isfinite(v).all() for v in (sa,ct,sigma,n2,pm,q)):
            raise ValueError("nonfinite thermodynamic output")
        def avg(v): return np.average(v,axis=-1,weights=w).tolist()
        estimates={str(k):np.array([mld(z,v,k) for v in sigma.T]) for k in MLD_THRESHOLDS}
        layers={}
        for low,high in [(float(z[0]),25.),(25.,50.),(50.,float(z[-1])),(0.,25.),(0.,50.),(0.,100.)]:
            values=[bounded_layer(z,v,low,high) for v in q.T]
            layers[f"{low:.6f}:{high:.6f}"]=None if values[0] is None else float(np.average(values,weights=w))
        mld_rows={}
        for k,v in estimates.items():
            valid=np.isfinite(v)
            mld_rows[k]=dict(crossings=int(valid.sum()),censored=int((~valid).sum()),
                            mean_m=float(np.average(v[valid],weights=w[valid])) if valid.any() else None,
                            native_comparison=weighted_metrics(v,native.values[i][mask],w) if native is not None else None)
        rows.append(dict(time=str(t.time.values[i]),cells=int(mask.sum()),n2_s2_inverse=avg(n2),
                         midpoint_pressure_dbar=avg(pm),negative_n2_fraction=avg(n2<0),
                         enthalpy_layers_J_m2=layers,mld=mld_rows))
    return dict(series=rows,depth_m=z.tolist(),dataset_version_target=VERSION,
                same_cycle_verified=False,physical_validation=False,operational=False,
                salinity_assumption="SP PSS-78; provider confirmation required",
                energy_reference="CT=0; potential enthalpy proxy per volume",
                native_mld_is_observation=False, native_definition_verified_202611=False,
                mld_reference_depth_m=10., historical_mld_threshold_kg_m3=.01,
                historical_mld_source="CMEMS-MED-PUM-006-013 issue 2.5 (2025-11), II.3 p.14",
                gsw_version=gsw.__version__)


def replay(t_path,s_path,t_sha,s_sha,native_path=None,native_sha=None):
    import io
    a=provenance.audit(t_path,s_path,t_sha,s_sha)
    # This cannot promote matching labels to common-cycle certification.
    with xr.open_dataset(io.BytesIO(provenance.verify(t_path,t_sha)),engine="h5netcdf") as t, xr.open_dataset(io.BytesIO(provenance.verify(s_path,s_sha)),engine="h5netcdf") as s:
        if native_path is None:
            out=diagnose(t.thetao,s.so)
        else:
            with xr.open_dataset(io.BytesIO(provenance.verify(native_path,native_sha)),engine="h5netcdf") as n:
                out=diagnose(t.thetao,s.so,n.mlotst)
            out["native_mld_sha256"]=native_sha
            # Compare labels without treating matching metadata as shared-cycle proof.
            with xr.open_dataset(io.BytesIO(provenance.verify(native_path,native_sha)),engine="h5netcdf") as n:
                out["native_mld_temperature_metadata"]=provenance.metadata(t.attrs,n.attrs)
                out["native_mld_salinity_metadata"]=provenance.metadata(s.attrs,n.attrs)
    out["provenance"]=a
    return out


if __name__=="__main__":
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--temperature",type=Path,required=True)
    p.add_argument("--salinity",type=Path,required=True)
    p.add_argument("--temperature-sha",required=True)
    p.add_argument("--salinity-sha",required=True)
    p.add_argument("--native-mld",type=Path)
    p.add_argument("--native-mld-sha")
    a=p.parse_args()
    if bool(a.native_mld)!=bool(a.native_mld_sha): p.error("native file and SHA required together")
    print(json.dumps(replay(a.temperature,a.salinity,a.temperature_sha,a.salinity_sha,a.native_mld,a.native_mld_sha),allow_nan=False,sort_keys=True))
