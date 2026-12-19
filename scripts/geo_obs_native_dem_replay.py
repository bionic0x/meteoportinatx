#!/usr/bin/env python3
"""Archived native IFS + pinned DSM: conditional, shared-boundary H10/H11 experiment."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import subprocess
import tempfile
import zipfile

from alp_surface_energy import Pack, CI, LF, SIGMA, step
from alp_h11_layer_enthalpy import advance, diagnose
from geo05_grandvalira_turbulent_interval import turbulent
from alp_h10_ifs72_coupled_replay import endpoints, interpolate, verify_atmosphere_zip
from alp_h10_ifs72_private_replay import fresh_decode, ATMOSPHERE_SHA
from alp_ifs72_frozen_recovery import run as reconstruct
from alp_h10_ifs72_thermal_feedback import paired
from alp_ifs72_precipitation_partition import load as load_precip, bounds
from alp_h10_ifs72_precipitation_snow import simulate as precipitation_replay
from alp_radiation_preserve import ARTIFACTS
from geo_obs_terrain import Terrain, PINS as DEM_PINS, solar, normal_incidence, ray_horizons, classify
from geo_obs_geo05_synthetic import load_boundary, SOURCES
from geo_obs_distributed_fields import partition, RES
from geo_obs_spatial_operator import canonical, sha

ARCHIVES={"coverage":17311866460,"original":17306374615,"selective":17312282626,
          "atmosphere":17313614425,"precipitation":17316176022}
CELL=(42.5,2.)
CYCLE="2026-12-18T06:00:00Z"
START=dt.datetime(2026,12,18,9,tzinfo=dt.timezone.utc)
LEAD=3
SECONDS=10800
SHORT_SECONDS=3600
STEP=300
SWE=120.
T0=-8.
ALBEDO=.8
EMISSIVITY=.99
DIRECT_FRACTION=.5
MODES=("HORIZONTAL_NATIVE","DSM_DIRECT_SCREEN")


def restore_original(root,key,aid,*,source=None):
    """Read pinned original ZIP from explicit local copy or Actions; no fallback."""
    run,size,h=ARTIFACTS[aid]
    path=root/(key+".zip")
    if source is not None:
        raw=(source/(key+".zip")).read_bytes()
        with path.open("xb") as f:f.write(raw)
        origin="EXPLICIT_LOCAL_COPY"
    else:
        endpoint=f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}"
        meta=json.loads(subprocess.run(["gh","api",endpoint],capture_output=True,check=True,timeout=30).stdout)
        if (meta["id"]!=aid or meta["workflow_run"]["id"]!=run or meta["size_in_bytes"]!=size
            or meta["digest"]!="sha256:"+h or meta["expired"]):
            raise ValueError("archive metadata differs from immutable pin")
        with path.open("xb") as f:
            subprocess.run(["gh","api",endpoint+"/zip"],stdout=f,stderr=subprocess.PIPE,check=True,timeout=180)
        origin="ACTIONS_ORIGINAL_READBACK_NOT_PRIVATE_STORE"
    if path.stat().st_size!=size or sha(path.read_bytes())!=h:
        raise ValueError("archive bytes differ")
    with zipfile.ZipFile(path) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:
            raise ValueError("invalid original ZIP")
    return path,{"key":key,"artifact_id":aid,"run_id":run,"bytes":size,"sha256":h,
                 "source":origin,"crc_verified":True}


def verify_grid(path):
    import eccodes as ec
    with zipfile.ZipFile(path) as z:
        raw=z.read("step3-2t.grib2")
    gid=ec.codes_new_from_message(raw)
    try:
        g={k:ec.codes_get(gid,k) for k in ("gridType","iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")}
        if g["gridType"]!="regular_ll" or any(abs(g[k]-.25)>1e-8 for k in ("iDirectionIncrementInDegrees","jDirectionIncrementInDegrees")):
            raise ValueError("native grid not the expected 0.25 degree regular lattice")
        return g
    finally:
        ec.codes_release(gid)


def restore_forcing(root,source=None):
    paths={};receipts=[]
    for key,aid in ARCHIVES.items():
        paths[key],r=restore_original(root,key,aid,source=source);receipts.append(r)
    grid=verify_grid(paths["atmosphere"])
    a_raw=verify_atmosphere_zip(paths["atmosphere"],ATMOSPHERE_SHA)
    count=fresh_decode(paths["atmosphere"],a_raw)
    out=root/"reconstructed-radiation.json"
    reconstruct(paths["coverage"],paths["original"],out,paths["selective"])
    rad_raw=out.read_bytes()
    rad=paired(json.loads(rad_raw));atm=endpoints(json.loads(a_raw))
    rows=load_precip(paths["precipitation"])
    if count!=125 or len(rad)!=24 or len(atm)!=25 or len(rows)!=25:
        raise ValueError("incomplete source archive")
    p=bounds(rows)
    choice=next(w for w in p["joint_witnesses"] if w["name"]=="min_snow")
    trial=precipitation_replay(rad,atm,choice["intervals"],mode="omit_non_snow",dt=300,
                               swe=100.,t0=-5.)
    reference={k:trial[k] for k in ("complete","termination","elapsed_seconds","mass_residual_kg_m2",
                                   "energy_residual_j_m2","totals","omitted_non_snow_mm")}
    reference["final_snapshot"]=trial["snapshots"][-1] if trial["snapshots"] else None
    reference["witness"]=choice["name"]
    return rad,atm,{"original_archives":receipts,"fresh_atmospheric_fields":125,
                   "verified_radiation_field_intervals":48,"fresh_precipitation_fields":50,
                   "native_grid_metadata":grid,"radiation_receipt_sha256":sha(rad_raw),
                   "atmosphere_receipt_sha256":sha(a_raw),"precipitation_selected_interval":p["intervals"][LEAD//3],
                   "separate_h10_72h_reference":reference}


def screen_factor(label):
    if label=="ILLUMINATED":return 1.
    if label in ("SELF_SHADOW","CAST_SHADOW"):return 1-DIRECT_FRACTION
    return None


def shared_experiment(sw,lw,forcing,factors):
    """Both engines receive identical prescribed boundary flux, no mass exchange.
    Stop before committing a step if either leaves common fixed-mass domain."""
    duration=len(forcing)*STEP
    if duration not in (SECONDS,SHORT_SECONDS) or len(factors)!=len(forcing):
        raise ValueError("forcing support")
    if any(f not in (1.,1-DIRECT_FRACTION,None) for f in factors):
        raise ValueError("invalid direct-screen factor")
    if any(f is None for f in factors):
        return {"status":"UNKNOWN_TERRAIN_SCREEN","elapsed_seconds":0,"final":None}
    pack=Pack(SWE,0.,-SWE*CI*T0)
    layers=[{"mass_kg_m2":m,"depth_m":m/300,"conductivity_w_m_k":k,
             "enthalpy_j_m2":m*CI*T0} for m,k in ((SWE*.25,.2),(SWE*.75,.3))]
    e0=SWE*CI*T0
    net=[]; sw_input=[]; max_m=max_e=0.
    reason="COMPLETE"
    rejection=None
    for met,f in zip(forcing,factors):
        h,_,_=turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],T0,.002)
        s=sw*f
        q=(1-ALBEDO)*s+EMISSIVITY*(lw-SIGMA*(T0+273.15)**4)+h
        try:
            new,led=step(pack,sw=s,lw=lw,surface_c=T0,albedo=ALBEDO,sensible=h,
                         latent=0.,ground=0.,rain_heat=0.,vapor_kg=0.,dt=STEP,emissivity=EMISSIVITY)
            row=advance(layers,surface_flux_w_m2=q,ground_flux_w_m2=0.,dt_seconds=STEP)
        except ValueError as exc:
            reason="OUTSIDE_SHARED_MODEL_DOMAIN";rejection=str(exc);break
        if row["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM" or led["runoff_kg_m2"]>1e-12 or abs(led["unallocated_j_m2"])>1e-8:
            reason="OUTSIDE_SHARED_FIXED_MASS_DOMAIN";rejection={"h11_status":row["status"],"h10_runoff_kg_m2":led["runoff_kg_m2"],"h10_unallocated_j_m2":led["unallocated_j_m2"]};break
        if abs(led["net_j_m2"]-q*STEP)>1e-6:
            raise ArithmeticError("boundary flux mismatch")
        pack,layers=new,row["layers"]
        net.append(q*STEP);sw_input.append(s*STEP)
        max_m=max(max_m,abs(led["mass_residual_kg_m2"]),abs(row["mass_residual_kg_m2"]))
        max_e=max(max_e,abs(led["energy_residual_j_m2"]),abs(row["energy_residual_j_m2"]))
    e=math.fsum(net);e10=pack.liquid*LF-pack.cold
    e11=math.fsum(x["enthalpy_j_m2"] for x in layers)
    m10=pack.ice+pack.liquid;m11=math.fsum(x["mass_kg_m2"] for x in layers)
    er=max(abs(e10-e0-e),abs(e11-e0-e));mr=max(abs(m10-SWE),abs(m11-SWE))
    if er>1e-5 or mr>1e-8:
        raise ArithmeticError("integrated common-boundary balance")
    final={"h10":{"ice":pack.ice,"liquid":pack.liquid,"cold_j_m2":pack.cold,
                  "bulk_temperature_c":-pack.cold/(pack.ice*CI),"enthalpy_j_m2":e10},
           "h11":{"layers":layers,"top_layer_temperature_c":diagnose(layers[0])["temperature_c"],
                  "enthalpy_j_m2":e11}}
    return {"status":reason,"elapsed_seconds":len(net)*STEP,
            "net_boundary_j_m2":e,"incident_shortwave_j_m2":math.fsum(sw_input),
            "mass_residual_kg_m2":mr,"energy_residual_j_m2":er,
            "max_step_mass_residual_kg_m2":max_m,"max_step_energy_residual_j_m2":max_e,
            "rejection":rejection,"last_supported_state":final,"final":final if len(net)*STEP==duration and reason=="COMPLETE" else None}


def make_geometry(terrain,site):
    import numpy as np
    from shapely.geometry import box
    from shapely.ops import transform
    from shapely import segmentize
    from pyproj import Transformer
    sp,source,area=partition(site)
    g,_=load_boundary(site)
    to_utm=Transformer.from_crs(4326,32631,always_xy=True).transform
    to_ll=Transformer.from_crs(32631,4326,always_xy=True).transform
    # Nominal nearest-node rectangular footprint, not an observed area average.
    nominal=transform(to_utm,segmentize(box(1.875,42.375,2.125,42.625),.001))
    records=[]
    for c in sp["cells"]:
        ix,iy=map(int,c["cell_id"].split(":"))
        poly=g.intersection(box(ix*RES,iy*RES,(ix+1)*RES,(iy+1)*RES))
        if not math.isclose(poly.area,c["area_m2"],rel_tol=1e-10,abs_tol=1e-5):
            raise ArithmeticError("geometry changed")
        shared=poly.intersection(nominal)
        p=poly.representative_point()
        lon,lat=to_ll(p.x,p.y)
        records.append(dict(c,lon=lon,lat=lat,native_overlap_area_m2=float(shared.area),
                            native_full_support=math.isclose(shared.area,poly.area,rel_tol=1e-10,abs_tol=1e-5)))
    lon=np.array([r["lon"] for r in records]);lat=np.array([r["lat"] for r in records])
    z,gx,gy=terrain.slopes(lon,lat)
    return sp,source,area,records,lon,lat,z,gx,gy


def site_run(terrain,site,rad,atm,duration=SECONDS):
    if duration not in (SECONDS,SHORT_SECONDS):
        raise ValueError("fixed experiment duration")
    sp,source,area,records,lon,lat,z,gx,gy=make_geometry(terrain,site)
    sw,lw=rad[LEAD//3]
    forcing=[interpolate(atm[LEAD],atm[LEAD+3],(o+STEP/2)/SECONDS) for o in range(0,duration,STEP)]
    flags=[[] for _ in records]
    # Keep one common native forcing cell; terrain affects only a conditional direct screen.
    for o in range(0,duration,STEP):
        t=START+dt.timedelta(seconds=o+STEP/2)
        e,n,u,az,el=solar(t,lat,lon)
        inc=normal_incidence(gx,gy,e,n,u)
        horizon=ray_horizons(terrain,lon,lat,az,z)[10000]
        for dst,label in zip(flags,classify(inc,el,horizon)):dst.append(str(label))
    by_mode={k:[] for k in MODES}
    cache={}
    for i,r in enumerate(records):
        finite_dem=all(math.isfinite(float(x)) for x in (z[i],gx[i],gy[i]))
        r["dem_known"]=finite_dem
        r["elevation_m"]=float(z[i]) if finite_dem else None
        r["slope_deg"]=math.degrees(math.atan(math.hypot(gx[i],gy[i]))) if finite_dem else None
        r["terrain_class_counts"]={k:flags[i].count(k) for k in sorted(set(flags[i]))}
        for mode in MODES:
            if not r["native_full_support"]:
                result={"status":"OUTSIDE_OR_PARTIAL_NATIVE_SUPPORT","elapsed_seconds":0,"final":None}
            elif not finite_dem:
                result={"status":"UNKNOWN_DEM","elapsed_seconds":0,"final":None}
            else:
                fac=tuple([1.]*len(forcing) if mode==MODES[0] else [screen_factor(k) for k in flags[i]])
                if fac not in cache:cache[fac]=shared_experiment(sw,lw,forcing,fac)
                result=cache[fac]
            by_mode[mode].append({"cell_id":r["cell_id"],"area_m2":r["area_m2"],**result})
    summaries={}
    for mode,rows in by_mode.items():
        done=[x for x in rows if x["status"]=="COMPLETE" and x["final"] is not None]
        known=math.fsum(x["area_m2"] for x in done)
        summaries[mode]={"termination_counts":{k:sum(x["status"]==k for x in rows) for k in sorted({x["status"] for x in rows})},
                         "elapsed_seconds_counts":{str(k):sum(x["elapsed_seconds"]==k for x in rows) for k in sorted({x["elapsed_seconds"] for x in rows})},
                         "complete_cells":len(done),"complete_area_m2":known,
                         "coverage_pct_domain":100*known/area,
                         "max_column_mass_residual_kg_m2":max((x["mass_residual_kg_m2"] for x in done),default=None),
                         "max_column_energy_residual_j_m2":max((x["energy_residual_j_m2"] for x in done),default=None),
                         "area_weighted_net_j_m2":math.fsum(x["area_m2"]*x["net_boundary_j_m2"] for x in done)/known if known else None,
                         "area_weighted_h10_bulk_c":math.fsum(x["area_m2"]*x["final"]["h10"]["bulk_temperature_c"] for x in done)/known if known else None,
                         "area_weighted_h11_top_layer_c":math.fsum(x["area_m2"]*x["final"]["h11"]["top_layer_temperature_c"] for x in done)/known if known else None}
    common=[(x,y) for x,y in zip(by_mode[MODES[0]],by_mode[MODES[1]]) if x["final"] is not None and y["final"] is not None]
    ca=math.fsum(x["area_m2"] for x,y in common)
    contrast={"cells":len(common),"area_m2":ca,
              "delta_net_j_m2_screen_minus_horizontal":math.fsum(x["area_m2"]*(y["net_boundary_j_m2"]-x["net_boundary_j_m2"]) for x,y in common)/ca if ca else None}
    return {"site":site,"duration_seconds":duration,"geometry":source,"support_sha256":sha(canonical(sp)),"domain_area_m2":area,
            "grid_cells":len(records),"dem_known_cells":sum(x["dem_known"] for x in records),
            "native_full_cells":sum(x["native_full_support"] for x in records),
            "native_footprint_overlap_m2":math.fsum(x["native_overlap_area_m2"] for x in records),
            "native_full_area_m2":math.fsum(x["area_m2"] for x in records if x["native_full_support"]),
            "native_radiation_mean_w_m2":{"ssrd":sw,"strd":lw},"records":records,
            "modes":summaries,"common_contrast":contrast,"fields":by_mode,
            "distinct_factor_trajectories":len(cache)}


def run(dem,source=None):
    with tempfile.TemporaryDirectory() as d:
        rad,atm,provenance=restore_forcing(Path(d),source)
    terrain=Terrain(dem)
    rows=[site_run(terrain,site,rad,atm) for site in SOURCES]
    short=[site_run(terrain,site,rad,atm,duration=SHORT_SECONDS) for site in SOURCES]
    full=any(x["modes"][MODES[0]]["complete_cells"] for x in rows)
    shorter=any(x["modes"][MODES[0]]["complete_cells"] for x in short)
    status="FULL_3H_SOME_SUPPORT" if full else "SHORT_WINDOW_ONLY" if shorter else "NO_COMPLETE_COMMON_SUPPORT"
    return {"schema":"geo-obs-native-dem-conditional-replay/0.1","is_synthetic_initial_state":True,
            "operational":False,"physical_validation":False,"ledger_eligible":False,
            "cycle_utc":CYCLE,"native_cell_latlon":CELL,"native_spacing_deg":.25,
            "window_start_utc":START.isoformat(),"window_seconds":SECONDS,"dt_seconds":STEP,
            "initial_swe_kg_m2":SWE,"initial_temperature_c":T0,"prescribed_surface_proxy_c":T0,
            "direct_fraction_hypothesis":DIRECT_FRACTION,"dem_sha256":DEM_PINS,
            "provenance":provenance,"rows":rows,"short_window_rows":short,"short_window_seconds":SHORT_SECONDS,
            "execution_status":status,"original_3h_failure_run":50537884899,
            "limitations":["IFS native node, not observed atmospheric fields or verified 250 m weather; other native nodes not decoded.",
                           "Nominal nearest-node footprint approximated in UTM with 0.001 degree edge segments; partial cells not filled.",
                           "DSM nominal 30 m sampled at representative points; not full-cell DEM mean, no lapse rate, slope-plane or sky-view correction.",
                           "Direct 50% of native horizontal shortwave is a hypothesis; terrain screen only, not actual direct/diffuse partition.",
                           "Fixed reference surface proxy, common net boundary, neutral sensible exchange; latent, precipitation, ground flux omitted in common fixed-mass experiment.",
                           "Separate native H10 precipitation reference is not spatial and not comparable to H11 fixed-mass field.",
                           "Historical replay, synthetic snow initialization, no radiometric skin measurement or independent skill.",
                           "Original 3h failure remains visible; 1h sensitivity uses the same native 3h mean and endpoint interpolation, never an hourly observation."]}


def self_test():
    assert screen_factor("ILLUMINATED")==1 and screen_factor("CAST_SHADOW")==.5
    assert screen_factor("MARGINAL") is None
    met={"air_c":-8.,"dewpoint_c":-10.,"pressure_hpa":800.,"wind_ms":0.}
    f=[met]*(SECONDS//STEP)
    r=shared_experiment(0.,SIGMA*(T0+273.15)**4,f,[1.]*len(f))
    assert r["status"]=="COMPLETE" and r["elapsed_seconds"]==SECONDS
    assert r["mass_residual_kg_m2"]<1e-8 and r["energy_residual_j_m2"]<1e-5
    assert shared_experiment(0.,300.,f,[None]*len(f))["final"] is None
    a=shared_experiment(100.,300.,f,[1.]*len(f))
    b=shared_experiment(100.,300.,f,[.5]*len(f))
    assert a["status"]==b["status"]=="COMPLETE"
    assert math.isclose(a["net_boundary_j_m2"]-b["net_boundary_j_m2"],(1-ALBEDO)*50*SECONDS,abs_tol=1e-6)
    print("Native common-boundary, direct-screen, unknown and conservation checks PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--dem",type=Path);p.add_argument("--originals",type=Path);p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.dem or not a.out:p.error("--dem and new --out required")
    r=run(a.dem,a.originals);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as o:json.dump(r,o,allow_nan=False);o.write("\n")
    for x in r["rows"]+r["short_window_rows"]:
        print(x["site"],x["duration_seconds"],"cells",x["grid_cells"],"DEM",x["dem_known_cells"],"native",x["native_full_cells"],"modes",x["modes"],"common",x["common_contrast"])
    print("execution_status",r["execution_status"])
    return 2 if r["execution_status"]=="NO_COMPLETE_COMMON_SUPPORT" else 0


if __name__=="__main__":
    raise SystemExit(main())
