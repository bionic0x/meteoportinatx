#!/usr/bin/env python3
"""Independent column scenarios on exact intersections of pinned resort boundaries."""
import argparse
import math
import json
from pathlib import Path
from alp_surface_energy import Pack, CI, SIGMA, LF, step
from alp_h11_layer_enthalpy import advance, diagnose
from geo_obs_geo05_synthetic import load_boundary, SOURCES
from geo_obs_h10_h11_adapter import adapt, KINDS
from geo_obs_spatial_operator import canonical, sha

RES=250
DT=300
STEPS=12
SCENARIOS={"WARMING":20., "COOLING":-20.}
SITES=tuple(SOURCES)


def partition(site):
    from shapely.geometry import box
    g,source=load_boundary(site)
    l,b,r,t=g.bounds
    ix0,ix1=math.floor(l/RES),math.ceil(r/RES)
    iy0,iy1=math.floor(b/RES),math.ceil(t/RES)
    if (ix1-ix0)*(iy1-iy0)>20000:
        raise ValueError("geometry grid budget")
    cells=[]
    for iy in range(iy0,iy1):
        for ix in range(ix0,ix1):
            overlap=g.intersection(box(ix*RES,iy*RES,(ix+1)*RES,(iy+1)*RES))
            a=float(overlap.area)
            if a>0:
                cells.append({"cell_id":f"{ix}:{iy}","area_m2":a,"eligible":True})
    area=math.fsum(c["area_m2"] for c in cells)
    if not math.isclose(area,g.area,rel_tol=1e-10,abs_tol=.001):
        raise ArithmeticError("boundary partition area closure")
    return {"schema":"geo-obs-common-support/0.1","grid_id":f"{site}:utm31:250m",
            "geometry_sha256":source["sha256_source"],"crs":"EPSG:32631",
            "working_resolution_m":RES,"cells":cells},source,float(g.area)


def trajectories(swe,temperature,flux):
    """Two separate physical engines, identical initial extensive state and imposed net flux."""
    pack=Pack(swe,0.,-swe*CI*temperature)
    layers=[{"mass_kg_m2":swe*.25,"depth_m":swe*.25/300,
             "conductivity_w_m_k":.2,"enthalpy_j_m2":swe*.25*CI*temperature},
            {"mass_kg_m2":swe*.75,"depth_m":swe*.75/300,
             "conductivity_w_m_k":.3,"enthalpy_j_m2":swe*.75*CI*temperature}]
    e0=-pack.cold
    max_m=max_e=0.
    for _ in range(STEPS):
        # Prescribed flux benchmark: LW balances emission, sensible supplies net flux.
        # Not a weather forcing or surface temperature retrieval.
        ts=-pack.cold/(pack.ice*CI)
        pack,led=step(pack,sw=0.,lw=SIGMA*(ts+273.15)**4,surface_c=ts,albedo=.8,
                      sensible=flux,latent=0.,ground=0.,rain_heat=0.,vapor_kg=0.,dt=DT)
        row=advance(layers,surface_flux_w_m2=flux,ground_flux_w_m2=0.,dt_seconds=DT)
        if row["status"]!="CONDITIONAL_PHASE_EQUILIBRIUM":
            raise ArithmeticError("unsupported layer step")
        layers=row["layers"]
        max_m=max(max_m,abs(led["mass_residual_kg_m2"]),abs(row["mass_residual_kg_m2"]))
        max_e=max(max_e,abs(led["energy_residual_j_m2"]),abs(row["energy_residual_j_m2"]))
    e10=pack.liquid*LF-pack.cold
    e11=math.fsum(x["enthalpy_j_m2"] for x in layers)
    m11=math.fsum(x["mass_kg_m2"] for x in layers)
    expected=e0+flux*DT*STEPS
    if max(abs(e10-expected),abs(e11-expected))>1e-5 or abs(pack.ice+pack.liquid-swe)>1e-8 or abs(m11-swe)>1e-8:
        raise ArithmeticError("distributed benchmark conservation")
    return {"H10_BULK_SNAPSHOT":{"ice":pack.ice,"liquid":pack.liquid,"cold_j_m2":pack.cold},
            "H11_LAYER_COLUMN":{"layers":layers},
            "max_mass_residual_kg_m2":max_m,"max_energy_residual_j_m2":max_e,
            "h10_bulk_temperature_c":-pack.cold/(pack.ice*CI),
            "h11_top_layer_temperature_c":diagnose(layers[0])["temperature_c"]}


def scenario(site,sp,source,area,label,flux):
    # Explicit synthetic checkerboard: no claim that variation follows terrain or meteorology.
    cache={}
    states={k:[] for k in KINDS}
    initial_mass=initial_energy=0.
    for c in sp["cells"]:
        ix,iy=map(int,c["cell_id"].split(":"))
        swe,temp=(80.,-5.) if (ix+iy)%2 else (120.,-8.)
        a=c["area_m2"]
        initial_mass+=a*swe
        initial_energy+=a*swe*CI*temp
        if (swe,temp) not in cache:
            cache[swe,temp]=trajectories(swe,temp,flux)
        tr=cache[swe,temp]
        for k in KINDS:
            states[k].append({"cell_id":c["cell_id"],"subcell_id":"full","area_m2":a,
                              "engine":k,"status":"SNOW","state":tr[k]})
    results={}
    for k,rows in states.items():
        part=[{n:x[n] for n in ("cell_id","subcell_id","area_m2")} for x in rows]
        # Synthetic experiment identity is not a forecast issue witness.
        state={"schema":"geo-obs-distributed-snow-state/0.1","is_synthetic":True,
               "operational":False,"ledger_eligible":False,"support":sp,
               "support_sha256":sha(canonical(sp)),"partition_sha256":sha(canonical(part)),
               "source_sha256":sha(canonical({"scenario":label,"states":rows})),
               "native_resolution_m":RES,"issued_utc":"2026-12-19T00:00:00Z",
               "frozen_utc":"2026-12-19T00:00:00Z","valid_start_utc":"2026-12-19T01:00:00Z",
               "valid_end_utc":"2026-12-19T01:00:00Z","subcells":rows}
        result=adapt(state)
        mr=result["known_mass_kg"]-initial_mass
        er=result["known_enthalpy_j"]-(initial_energy+flux*DT*STEPS*area)
        if abs(mr)>max(1e-6,initial_mass*1e-12) or abs(er)>max(.1,abs(initial_energy)*1e-12):
            raise ArithmeticError("domain extensive conservation")
        results[k]={"input_sha256":sha(canonical(state)),"state_field":state,
                    "mass_residual_kg":mr,"energy_residual_j":er,
                    "final_mass_kg":result["known_mass_kg"],"final_enthalpy_j":result["known_enthalpy_j"],
                    "field":result["cells"]}
    return {"site":site,"scenario":label,"forcing_net_w_m2":flux,"duration_s":STEPS*DT,
            "geometry":source,"area_m2_utm_planar":area,"cells":len(sp["cells"]),
            "grid_spacing_m":RES,"initial_mass_kg":initial_mass,"initial_enthalpy_j":initial_energy,
            "unique_column_scenarios":len(cache),"engines":results,
            "column_checks":[{"initial_swe":k[0],"initial_temperature_c":k[1],
                              **{a:v for a,v in t.items() if a not in KINDS}} for k,t in cache.items()]}


def run():
    rows=[]
    for site in SITES:
        sp,source,area=partition(site)
        for label,flux in SCENARIOS.items():
            rows.append(scenario(site,sp,source,area,label,flux))
    return {"schema":"geo-obs-distributed-physical-scenarios/0.1","is_synthetic":True,
            "physical_validation":False,"operational":False,"ledger_eligible":False,
            "geometry_verified_against_pinned_osm_bytes":True,"rows":rows,
            "limitations":["Real archived resort boundary, not surveyed or skiable/piste area.",
                           "250 m geometric partition is not meteorological resolution.",
                           "Only two explicit synthetic initial states and imposed fluxes; no observed initialization, DEM or NWP downscaling.",
                           "No advection, lateral exchange, precipitation, assimilation or real forward observation field.",
                           "H11 layer temperature and H10 bulk temperature are not radiometric skin temperature."]}


def self_test():
    for q in SCENARIOS.values():
        tr=trajectories(80.,-5.,q)
        assert abs(tr[KINDS[0]]["ice"]-80)<1e-8
        assert tr["max_energy_residual_j_m2"]<1e-5
    print("H10/H11 separate prescribed-flux trajectories PASS")


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:
        self_test();return 0
    if not a.out:
        p.error("--out required")
    r=run();r["sha256_receipt"]=sha(canonical(r))
    with a.out.open("x",encoding="utf-8") as o:json.dump(r,o,allow_nan=False);o.write("\n")
    for x in r["rows"]:
        print(x["site"],x["scenario"],x["cells"],x["area_m2_utm_planar"],
              {k:(v["mass_residual_kg"],v["energy_residual_j"]) for k,v in x["engines"].items()})
    return 0


if __name__=="__main__":
    raise SystemExit(main())
