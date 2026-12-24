"""Experimental same-height, same-regime donor interpolation; never a snowmaking gate."""
import math
from subgrid_thermodynamic_profile import at,site_envelope,FIELDS

def unknown(reason):
    return {"state":"UNKNOWN","reason":reason,"temperature_c":None,"wet_bulb_c":None,"operational":False}

def reconstruct(tri,profiles,target,*,grid,cycle,valid_at,datum_verified,regime_verified,offset_m,max_radius_km=5):
    """Caller must separately authenticate datum, regime and native profile receipts.
    Profiles indexed by exact native (lat,lon), never mix resolutions or times.
    Report donor spread, not a calibrated prediction interval.
    """
    if datum_verified is not True:return unknown("DATUM_NOT_VERIFIED")
    if regime_verified is not True or not target.get("regime"):return unknown("REGIME_NOT_VERIFIED")
    if not tri or len(tri)!=3:return unknown("NO_SURROUNDING_TRIANGLE")
    if grid not in ("001","0025") or not cycle or not valid_at:return unknown("IDENTITY")
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (target.get("lat"),target.get("lon"),target.get("z_m"),offset_m,max_radius_km)) or offset_m<0 or not 0<max_radius_km<=8:return unknown("INVALID_COORDINATES")
    weights=[];values=[];bounds=[];cells=set()
    for r in tri:
        cell=tuple(r["cell"]);w=r["weight"]
        if cell in cells or len(cell)!=2 or not all(type(v) in (int,float) and math.isfinite(v) for v in (*cell,w,r["terrain_m"])) or not 0<w<1:return unknown("INVALID_TRIANGLE")
        cells.add(cell)
        dy=(cell[0]-target["lat"])*111.195;dx=(cell[1]-target["lon"])*111.195*math.cos(math.radians(target["lat"]))
        if math.hypot(dx,dy)>max_radius_km+1e-8:return unknown("DISTANCE")
        p=profiles.get(cell)
        if p is None or any(p.get(k)!=v for k,v in (("grid",grid),("cycle",cycle),("valid_at",valid_at),("regime",target["regime"]))):return unknown("MISSING_COMMON_DONOR")
        if p.get("source_verified") is not True or p.get("terrain_m")!=r["terrain_m"]:return unknown("UNVERIFIED_DONOR_IDENTITY")
        h=target["z_m"]-p["terrain_m"]
        if not 10+offset_m<=h<=625-offset_m:return unknown("NO_COMPLETE_VERTICAL_SUPPORT")
        e=site_envelope(p["column"],p["terrain_m"],target["z_m"],offset_m,datum_verified=True)
        a=at(p["column"],h)
        if e["state"]!="CONDITIONAL_INTERPOLATION" or a is None:return unknown("NO_COMPLETE_VERTICAL_SUPPORT")
        weights.append(w);values.append(a);bounds.append(e["envelope"])
    if abs(sum(weights)-1)>1e-9:return unknown("WEIGHT_SUM")
    # Positive weights must reconstruct the target, not merely form a triangle elsewhere.
    for j,k in enumerate(("lat","lon")):
        if abs(sum(w*float(r["cell"][j]) for w,r in zip(weights,tri))-target[k])>1e-7:return unknown("TARGET_OUTSIDE_TRIANGLE")
    out={k:sum(w*a[k] for w,a in zip(weights,values)) for k in FIELDS if k!="pressure_pa"}
    out["pressure_pa"]=math.exp(sum(w*math.log(a["pressure_pa"]) for w,a in zip(weights,values)))
    if out["native_tw_c"]>out["t_c"]+.0001:return unknown("INCONSISTENT_TW")
    env={k:[min(a[k][0] for a in bounds),max(a[k][1] for a in bounds)] for k in FIELDS}
    return {"state":"EXPERIMENTAL_DONOR_INTERPOLATION","values":out,"donor_spread":env,
            "grid":grid,"cycle":cycle,"valid_at":valid_at,"regime":target["regime"],
            "cells":[r["cell"] for r in tri],"wind_verified":False,"calibrated":False,
            "skill_verified":False,"operational":False,"snowmaking_decision":None}
