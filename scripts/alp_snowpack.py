#!/usr/bin/env python3
"""H9: conditional snow mass/volume bucket, independent of RC3 publication."""
import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from statistics import median

from alp_microclimate import STATIONS, column, field, interpolate, read_records, utc
from geo05_simulador import SUPUESTOS, f_produccion

LF=0.334  # MJ/kg
P=SUPUESTOS["central"]
SCENARIOS={"bare":(0,300,False),"initial30":(30,300,False),
           "initial90":(90,450,False),"machine_patch30":(30,300,True)}
# Experimental coefficients, not measured/calibrated at Alp 2500.
PARAMS={"phase_snow_tw_c":-1,"phase_rain_tw_c":1,"fresh_density_kg_m3":120,
        "max_density_kg_m3":550,"compaction_tau_h":120,"liquid_capacity_fraction":0.05,
        "refreeze_mm_per_c_h":0.2,"ddf_mm_c_day":3.5,"albedo":0.75,
        "direct_transmission_multiplier":0.5,"solar_hours_utc":[8,9,10,11,12,13,14,15,16]}


def finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def snow_fraction(tw):
    return max(0.,min(1.,(1-tw)/2))


def solar_hour(daily,hour):
    # Fixed December daylight proxy, normalized so the sum equals daily.
    # No cloud, diffuse, longwave or measured flux.
    weights=[math.sin(math.pi*(i+0.5)/9) for i in range(9)]
    return daily*weights[hour-8]/sum(weights) if 8<=hour<=16 else 0.


def advance(state,t,tw,pr,rad,art=0.,*,natural_swe_mm=None,fresh_density_kg_m3=None,radiation_transmission=None,snow_albedo=None):
    """kg/m2 == mm SWE; depth via solid volume; liquid bucket with explicit runoff.

    Optional native solid mass replaces only the Tw partition. Density affects volume, not mass.
    Legacy callers retain the original Tw partition and fixed density.
    """
    vals=(*state,t,tw,pr,rad,art)
    if not all(finite(v) for v in vals) or min(pr,rad,art,*state)<0 or tw>t+0.1:
        raise ValueError("invalid forcing/state")
    ice,liquid,volume=state
    before=ice+liquid
    natural=pr*snow_fraction(tw) if natural_swe_mm is None else natural_swe_mm
    rho=PARAMS["fresh_density_kg_m3"] if fresh_density_kg_m3 is None else fresh_density_kg_m3
    if not finite(natural) or not 0<=natural<=pr or not finite(rho) or not 0<rho<=917:
        raise ValueError("invalid native solid mass or fresh snow density")
    transmission=PARAMS["direct_transmission_multiplier"] if radiation_transmission is None else radiation_transmission
    if not finite(transmission) or not 0<=transmission<=1:
        raise ValueError("invalid radiation transmission")
    albedo=PARAMS["albedo"] if snow_albedo is None else snow_albedo
    if not finite(albedo) or not 0<=albedo<=1:
        raise ValueError("invalid snow albedo")
    rain=pr-natural
    ice+=natural+art
    volume+=natural/rho+art/P["rho_prod"]
    liquid+=rain
    # Empirical degree-hour term plus conditional absorbed direct radiation.
    # Not a complete surface energy balance; additive melt is a sensitivity.
    energy=LF*PARAMS["ddf_mm_c_day"]*max(t,0)/24
    if t>=0:
        energy+=rad*(1-albedo)*transmission
        energy+=rain*0.00418*t
    melt=min(ice,energy/LF)
    if ice:
        volume*=1-melt/ice
    ice-=melt
    liquid+=melt
    refreeze=min(liquid,PARAMS["refreeze_mm_per_c_h"]*max(0.,-t)) if ice>0 else 0.
    ice+=refreeze
    volume+=refreeze/917
    liquid-=refreeze
    runoff=max(0.,liquid-ice*PARAMS["liquid_capacity_fraction"])
    liquid-=runoff
    if ice>0 and volume>0:
        # Preserve already dense ice; compaction must not expand the layer.
        target=min(volume,ice/PARAMS["max_density_kg_m3"])
        volume=target+(volume-target)*math.exp(-1/PARAMS["compaction_tau_h"])
    else:
        volume=0.
    residual=before+pr+art-ice-liquid-runoff
    if abs(residual)>1e-8:
        raise ArithmeticError("mass balance failed")
    return (ice,liquid,volume),{"natural_mm":natural,"rain_mm":rain,"art_mm":art,
        "melt_mm":melt,"refreeze_mm":refreeze,"runoff_mm":runoff,
        "melt_potential_mj_m2":energy,"mass_residual_mm":residual}


def production(tw,wind):
    if not finite(tw) or not finite(wind) or wind<0:
        return None
    q=0. if wind>P["v_paro_ms"] else f_produccion(tw,P,P["agua_C"])*P["q_nom_ls"]*3.6
    return q,q*1000*P["eta"],(P["kw_maquina"] if q>0 else 0)+q*P["kwh_bombeo_m3"]


def run_series(forcing,initial,machine=False):
    swe,rho=initial
    state=(float(swe),0.,swe/rho)
    return run_state_series(forcing,state,machine)


def run_state_series(forcing,state,machine=False):
    """Replay explicit solid/liquid/volume state; no implicit ageing."""
    if len(state)!=3 or not all(finite(v) and v>=0 for v in state):
        raise ValueError("invalid initial state")
    ice,liquid,volume=state
    if ((ice==0)!=(volume==0) or ice>917*volume+1e-8
            or ice/917+liquid/1000>volume+1e-10 or (ice==0 and liquid>0)):
        raise ValueError("inconsistent initial state")
    results=[]
    alive=True
    for f in forcing:
        if f is None or (machine and f["machine"] is None):
            alive=False
        if not alive:
            results.append(None)
            continue
        q,mass,kwh=f["machine"] if machine else (0.,0.,0.)
        # Per-gun hypothetical patch, not whole piste, no overlap assessment.
        art=mass/P["area_influencia_m2"] if machine else 0.
        state,flux=advance(state,f["t"],f["tw"],f["pr"],f["rad"],art)
        ice,liq,vol=state
        results.append([round(ice+liq,3),round(vol*100,3),round(liq,3),
                        round(ice/vol,2) if vol else None,round(flux["natural_mm"],3),
                        round(flux["rain_mm"],3),round(art,3),round(flux["melt_mm"],3),
                        round(flux["refreeze_mm"],3),round(flux["runoff_mm"],3),
                        round(q,3),round(kwh,3),round(flux["melt_potential_mj_m2"],5)])
    return results


def gun_groups(path,domains):
    groups=defaultdict(list)
    seen=set()
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["osm_id"] in seen:
                raise ValueError("duplicate gun")
            seen.add(r["osm_id"])
            oid=r["pista_candidatas"]
            if r["pista_estado"]=="asociada_controlada" and domains.get(oid)=="masella":
                try:
                    z=float(r["dem_z"])
                except ValueError:
                    z=None
                groups[oid].append(z if finite(z) else None)
    return groups,len(seen)


def forcing_for(row,model,axis,z,rad,guns):
    times=[utc(t) for t in row["hourly"]["time"]]
    if len(set(times))!=len(times) or any(b-a!=timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("noncontiguous forcing axis")
    lookup={t:i for i,t in enumerate(times)}
    n=len(times)
    out=[]
    for stamp in axis:
        t=utc(stamp)
        i=lookup.get(t)
        if i is None or rad is None or z is None:
            out.append(None)
            continue
        pts=column(row,model,i)
        v=interpolate(pts,z)
        pr=field(row,model,"precipitation",i,n,("mm",))
        wind=field(row,model,"wind_speed_10m",i,n,("m/s","m s-1","m s⁻¹"))
        if v is None or pr is None or pr<0:
            out.append(None)
            continue
        # Coarse model wind at 10 m; not local nozzle wind.
        machines=[]
        for gz in guns:
            g=interpolate(pts,gz)
            machines.append(production(g["tw_c"],wind) if g else None)
        machine=tuple(sum(a[j] for a in machines)/len(machines) for j in range(3)) if machines and all(a is not None for a in machines) else None
        out.append({"t":v["t_c"],"tw":v["tw_c"],"pr":pr,
                    "rad":solar_hour(rad,t.hour),"machine":machine})
    return out


def digest(b):
    return hashlib.sha256(b).hexdigest()


def build(mesh_raw,dyn_raw,archive,guns_file):
    mesh,dyn=map(json.loads,(mesh_raw,dyn_raw))
    if (mesh.get("schema")!="alp-mesh/1" or dyn.get("schema")!="alp-dynamic/1"
            or dyn["source_sha256"]["mesh"]!=digest(mesh_raw) or dyn["calibrated"] is not False):
        raise ValueError("inconsistent snowpack input")
    axis=dyn["axis"]
    if len(axis)!=240 or any(utc(b)-utc(a)!=timedelta(hours=1) for a,b in zip(axis,axis[1:])):
        raise ValueError("invalid snowpack axis")
    records={h:r for r,h in read_records(archive)}
    groups,count=gun_groups(guns_file,dyn["domains"])
    models=[]
    for m in dyn["models"]:
        rec=records[m["record_sha256"]]
        if rec["modelo"]!=m["model"] or rec["tiempos"]["inicializacion_utc"]!=m["cycle"] or rec["tiempos"]["inicializacion_estado"]!="OK":
            raise ValueError("forcing identity mismatch")
        if utc(rec["tiempos"]["descarga_utc"])>=utc(axis[0]):
            raise ValueError("forcing downloaded after first valid hour")
        rows=rec["original"]["json"]
        rows=rows if isinstance(rows,list) else [rows]
        if len(rows)!=len(rec["puntos"]):
            raise ValueError("forcing location mismatch")
        byid={p["id"]:r for p,r in zip(rec["puntos"],rows)}
        paths={}
        for p in mesh["paths"]:
            if p["kind"]!="piste":
                continue
            oid=p["id"]
            domain=dyn["domains"][oid]
            row=byid.get(STATIONS[domain])
            if row is None or row.get("utc_offset_seconds")!=0:
                raise ValueError("missing/invalid station forcing")
            elev=[v[2] for v in p["samples"]]
            radiation=[v[0] for v in p["solar"]]
            z=median(elev) if elev and all(finite(v) for v in elev) else None
            rad=median(radiation) if radiation and all(finite(v) and v>=0 for v in radiation) else None
            fs=forcing_for(row,m["model"],axis,z,rad,groups[oid])
            scenarios={name:run_series(fs,(swe,rho),machine) for name,(swe,rho,machine) in SCENARIOS.items()
                       if not machine or groups[oid]}
            paths[oid]={"domain":domain,"representative_elevation_m":z,"dec21_potential_mj_m2_day":rad,
                        "mapped_candidate_guns":len(groups[oid]),"scenarios":scenarios}
        models.append({"model":m["model"],"cycle":m["cycle"],"record_sha256":m["record_sha256"],"paths":paths})
    return {"schema":"alp-snowpack/1","axis":axis,"models":models,
            "source_sha256":{"mesh":digest(mesh_raw),"dynamic":digest(dyn_raw),"guns":digest(guns_file.read_bytes())},
            "columns":["swe_mm","depth_cm","liquid_mm","solid_density_kg_m3","natural_swe_mm","rain_mm","artificial_swe_mm",
                       "melt_mm","refreeze_mm","runoff_mm","water_m3_per_gun","energy_kwh_per_gun","melt_potential_mj_m2"],
            "initial_scenarios":SCENARIOS,"parameters":PARAMS,"machine_parameters":P,
            "mapped_guns":count,"allocated_guns":sum(map(len,groups.values())),
            "actual_initial_pack":None,"actual_depth":None,"actual_production":None,"opening_probability":None,
            "calibrated":False,"scope":"conditional representative piste patch; no whole-piste depth or operational claim"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("mesh","dynamic","archive","guns","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    result=build(a.mesh.read_bytes(),a.dynamic.read_bytes(),a.archive,a.guns)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"models":[{"model":m["model"],"pistes":len(m["paths"]),
          "known_piste_hours":sum(v is not None for p in m["paths"].values() for v in p["scenarios"]["bare"]),
          "known_machine_patch_hours":sum(v is not None for p in m["paths"].values() for v in p["scenarios"].get("machine_patch30",[]))}
          for m in result["models"]],"mapped_guns":result["mapped_guns"],"allocated_guns":result["allocated_guns"]}))


if __name__=="__main__":
    main()
