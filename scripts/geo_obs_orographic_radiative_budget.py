#!/usr/bin/env python3
"""Conditional slope-plane SW/LW budget from exact frozen IFS receipt and pinned DSM."""
import argparse
from datetime import datetime,timedelta
import json
import math
from pathlib import Path
from geo_obs_native_dem_replay import NODES,node_key,make_geometry,STEP,SECONDS,START
from geo_obs_terrain import Terrain,PINS,solar,normal_incidence,ray_horizons,classify
from geo05_grandvalira_tilted_sky import tilted_view
from geo_obs_atmospheric_packing_audit import source_receipt, RECEIPT_SHA
from geo_obs_spatial_operator import canonical,sha
from alp_surface_energy import SIGMA

FRACTIONS=(0.,.5,1.)
GROUND_ALBEDOS=(.3,.8)
GROUND_TEMPS=(-10.,0.)
SNOW_ALBEDO=.8
SNOW_TEMP=-8.
EMISSIVITY=.99
GROUND_EMISSIVITY=.98
SITES=("masella","la-molina","grandvalira")


def budget(ghi,lw,native_up,low_inc,high_inc,view,f,ground_albedo,ground_c):
    vals=(ghi,lw,native_up,low_inc,high_inc,view,f,ground_albedo,ground_c)
    if not all(type(v) in (int,float) and math.isfinite(v) for v in vals):
        raise ValueError("nonfinite radiative input")
    if not (0<=ghi<=1600 and 0<=lw<=1600 and 0<=native_up<=1 and
            0<=low_inc<=high_inc<=1 and 0<=view<=1 and 0<=f<=1 and
            0<=ground_albedo<=1 and -50<=ground_c<=40):
        raise ValueError("radiative domain")
    direct=ghi*f;diffuse=ghi*(1-f)
    if direct>0 and (native_up<.05 or direct/native_up>1415):
        return None
    dni=direct/native_up if direct else 0.
    dif=diffuse*view
    reflected=ghi*ground_albedo*(1-view)
    incoming_lw=lw*view+GROUND_EMISSIVITY*SIGMA*(ground_c+273.15)**4*(1-view)
    emitted=SIGMA*(SNOW_TEMP+273.15)**4
    net_lw=EMISSIVITY*(incoming_lw-emitted)
    native_net=(1-SNOW_ALBEDO)*ghi+EMISSIVITY*(lw-emitted)
    beam=[dni*low_inc,dni*high_inc]
    sw=[x+dif+reflected for x in beam]
    net=[(1-SNOW_ALBEDO)*v+net_lw for v in sw]
    if min(sw)<0 or net[0]>net[1]:
        raise ArithmeticError("radiative order")
    return {"effective_dni_w_m2":dni,"direct_w_m2_bounds":beam,
            "diffuse_w_m2":dif,"reflected_w_m2":reflected,
            "incoming_lw_w_m2":incoming_lw,"net_lw_w_m2":net_lw,
            "incoming_sw_w_m2_bounds":sw,"net_radiation_w_m2_bounds":net,
            "native_horizontal_net_w_m2":native_net,
            "delta_net_w_m2_bounds":[v-native_net for v in net]}


def geometry(terrain,site,source):
    import numpy as np
    sp,origin,area,records,lon,lat,z,gx,gy=make_geometry(terrain,site)
    if sha(canonical(sp))!=source["support_sha256"] or origin!=source["geometry"]:
        raise ValueError("geometry source differs from frozen replay")
    before={x["cell_id"]:x for x in source["records"]}
    if len(before)!=len(records):raise ValueError("geometry inventory")
    for x in records:
        prior=before[x["cell_id"]]
        for k in ("area_m2","native_node","native_full_support","lat","lon"):
            if x[k]!=prior[k]:raise ValueError("frozen geometry mapping differs")
    hs={5000:[],10000:[]}
    for azimuth in range(0,360,5):
        h=ray_horizons(terrain,lon,lat,np.full(lon.shape,float(azimuth)),z)
        for radius in hs:hs[radius].append(h[radius])
    hs={radius:np.stack(v,axis=1) for radius,v in hs.items()}
    lower=np.zeros(len(records));upper=lower.copy();unknown=np.zeros(len(records),dtype=bool)
    marginal=np.zeros(len(records),dtype=int)
    start=datetime.fromisoformat(START.isoformat())
    for offset in range(0,SECONDS,STEP):
        t=start+timedelta(seconds=offset+STEP/2)
        e,n,u,az,el=solar(t,lat,lon)
        inc=normal_incidence(gx,gy,e,n,u)
        h=ray_horizons(terrain,lon,lat,az,z)[10000]
        c=classify(inc,el,h)
        positive=np.maximum(0.,inc)
        lower+=np.where(c=="ILLUMINATED",positive,0.)
        upper+=np.where((c=="ILLUMINATED")|(c=="MARGINAL"),positive,0.)
        marginal+=(c=="MARGINAL")
        unknown|=(c=="UNKNOWN")
    lower/=SECONDS//STEP;upper/=SECONDS//STEP
    for i,x in enumerate(records):
        if not all(math.isfinite(float(v)) for v in (z[i],gx[i],gy[i])):
            x.update(status="UNKNOWN_DSM");continue
        slope=math.degrees(math.atan(math.hypot(gx[i],gy[i])))
        aspect=math.degrees(math.atan2(-gx[i],-gy[i]))%360
        views={}
        for radius in hs:
            angles=[float(v) if math.isfinite(float(v)) else None for v in hs[radius][i]]
            views[str(radius)]={method:tilted_view(slope,aspect,angles,method,2.5) for method in ("linear","upper_bracket")}
        fine=tilted_view(slope,aspect,[float(v) if math.isfinite(float(v)) else None for v in hs[10000][i]],"linear",1.25)
        x.update(status="GEOMETRY_AVAILABLE",slope_deg=slope,aspect_deg=aspect,elevation_m=float(z[i]),
                 tilted_sky_factors=views,tilted_sky_10km_fine=fine,
                 direct_incidence_lower=float(lower[i]) if not unknown[i] else None,
                 direct_incidence_upper=float(upper[i]) if not unknown[i] else None,
                 marginal_steps=int(marginal[i]),known_solar_horizon=not bool(unknown[i]))
    return records,area


def native_sun(node):
    import numpy as np
    values=[]
    for o in range(0,SECONDS,STEP):
        _,_,u,_,_=solar(START+timedelta(seconds=o+STEP/2),np.array([node[0]]),np.array([node[1]]))
        values.append(max(0.,float(u[0])))
    return math.fsum(values)/len(values)


def summarize(records,area,rad,native):
    rows=[]
    for f in FRACTIONS:
        for albedo in GROUND_ALBEDOS:
            for temp in GROUND_TEMPS:
                for method in ("linear","upper_bracket"):
                    known=[];counts={}
                    for x in records:
                        reason=None;b=None
                        if not x["native_full_support"]:reason="PARTIAL_NATIVE_SUPPORT"
                        elif x["status"]!="GEOMETRY_AVAILABLE":reason=x["status"]
                        elif x["tilted_sky_factors"]["10000"][method] is None:reason="UNKNOWN_SKY"
                        elif f and not x["known_solar_horizon"]:reason="UNKNOWN_DIRECT_HORIZON"
                        else:
                            key=node_key(tuple(x["native_node"]))
                            sw,lw=rad[key]
                            b=budget(sw,lw,native[key],x["direct_incidence_lower"] if f else 0.,
                                     x["direct_incidence_upper"] if f else 0.,x["tilted_sky_factors"]["10000"][method],
                                     f,albedo,temp)
                            if b is None:reason="BEAM_CEILING_OR_LOW_SUN"
                        counts[reason or "COMPLETE"]=counts.get(reason or "COMPLETE",0)+1
                        if b is not None:known.append({"cell_id":x["cell_id"],"area_m2":x["area_m2"],**b})
                    support=math.fsum(x["area_m2"] for x in known)
                    def avg(k):return [math.fsum(x["area_m2"]*x[k][i] for x in known)/support for i in (0,1)] if support else None
                    rows.append({"fraction":f,"surrounding_albedo":albedo,"surrounding_c":temp,"horizon_method":method,
                        "counts":counts,"complete_cells":len(known),"complete_planar_area_m2":support,
                        "coverage_pct_domain":100*support/area,"planar_area_weighted_net_w_m2_bounds":avg("net_radiation_w_m2_bounds"),
                        "planar_area_weighted_delta_net_w_m2_bounds":avg("delta_net_w_m2_bounds"),
                        "fields":known})
    return rows


def run(dem,archive=None):
    d=source_receipt(archive);terrain=Terrain(dem)
    nodes=d["provenance"]["target_nodes"]
    rad={}
    for key,v in nodes.items():
        by={x["field"]:x["mean_w_m2"] for x in v["radiation_intervals"] if x["start_lead_h"]==3 and x["end_lead_h"]==6}
        if set(by)!={"ssrd","strd"}:raise ValueError("missing exact native interval")
        rad[key]=(by["ssrd"],by["strd"])
    native={node_key(n):native_sun(n) for n in NODES}
    sites=[]
    for source in d["rows"]:
        site=source["site"]
        if site not in SITES:raise ValueError("unexpected site")
        cells,area=geometry(terrain,site,source)
        scenarios=summarize(cells,area,rad,native)
        sites.append({"site":site,"domain_area_m2":area,"cells":cells,"scenarios":scenarios})
    if {s["site"] for s in sites}!=set(SITES):raise ValueError("incomplete site inventory")
    return {"schema":"geo-obs-orographic-radiative-budget/0.1","source_receipt_sha256":RECEIPT_SHA,
            "dem_sha256":PINS,"window_start_utc":START.isoformat(),"window_seconds":SECONDS,
            "native_ghi_lw_w_m2":rad,"native_mean_positive_solar_up":native,"rows":sites,
            "operational":False,"ledger_eligible":False,"physical_validation":False,
            "limitations":["Exact native 3h energy means; effective constant DNI with hypothetical direct fractions, not measured direct radiation.",
                           "5-degree DSM horizon samples, 5/10 km, 2-degree ambiguity band; marginal direct incidence lower/upper are conditional scenarios, not certified physical bounds.",
                           "Diffuse isotropic, tilted sky factor, single-bounce Lambertian surroundings under assumed albedo/temperature, no multiple scattering, anisotropy or LW reflection.",
                           "Fixed snow albedo and surface proxy; slope-plane flux, planar area-weighted diagnostic only. No true-slope extensive energy, no H10/H11 state update.",
                           "Native DEM sample is representative point, not area mean. No measured snow/irradiance or independent physical validation."]}


def self_test():
    v=budget(200.,300.,.5,.5,.5,1.,.5,.3,-10.)
    assert abs(v["incoming_sw_w_m2_bounds"][0]-200)<1e-9
    assert abs(v["delta_net_w_m2_bounds"][0])<1e-9
    shadow=budget(200.,300.,.5,0.,.5,1.,.5,.3,-10.)
    assert shadow["direct_w_m2_bounds"]==[0.,100.]
    assert budget(200.,300.,.01,0.,.1,1.,1.,.3,0.) is None
    assert budget(200.,300.,.01,0.,.1,1.,0.,.3,0.) is not None


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--dem",type=Path);p.add_argument("--archive",type=Path);p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.dem or not a.out:p.error("--dem and --out required")
    r=run(a.dem,a.archive);r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as f:json.dump(r,f,allow_nan=False);f.write("\n")
    for x in r["rows"]:
        for s in x["scenarios"]:
            if (s["fraction"],s["surrounding_albedo"],s["surrounding_c"],s["horizon_method"])==(.5,.8,-10.,"linear"):
                print(x["site"],{k:v for k,v in s.items() if k!="fields"})
    return 0


if __name__=="__main__":
    raise SystemExit(main())
