#!/usr/bin/env python3
"""Frozen Cadí warm-event replay using the shared one-layer ice/liquid kernel."""
import argparse
import hashlib
import json
import math
import statistics
import zipfile
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path

from geo05_grandvalira_liquid_retention import state, advance, CI, LF, LS, LV
from geo05_warm_episode_screen import metadata
from geo05_cadi_wind_pressure import verify_meta
from geo05_cadi_energy_closure import paired

FILES = {
    "xema": ("geo05-xema-november-warm-screen-50493768033.zip", "3335cec84f118bd45cd8fd5483fa16bc1fcdd615f4c4e2f3b5c6becaefb14ce9"),
    "wind": ("geo05-cadi-wind-pressure-50495156008.zip", "ef60c7cea5d1cf758353a14b3e87d504d223275c98d7ac76ef56e0a5d09eb171"),
    "era5": ("geo05-cadi-arco-era5-radiation-50497293960.zip", "4b61cd2bfd66aacfff5836a2c4087b7570399798a9c3de2c2a7781077cd7485f"),
}
SIGMA = 5.670374419e-8
START = datetime(2026, 11, 9)
LABELS = tuple(START+timedelta(minutes=30*i) for i in range(24))
DURATION = 43200
STEPS = (300, 120)
MAX_ARCHIVE = 64*1024*1024


def digest(b):
    return hashlib.sha256(b).hexdigest()


def forcing(root):
    """Use pinned, previously independently decoded receipt; verify every raw member."""
    with ExitStack() as stack:
        z = {}
        for k, (name, pin) in FILES.items():
            path = root/name
            if path.stat().st_size>MAX_ARCHIVE or digest(path.read_bytes())!=pin:
                raise ValueError("Frozen archive identity mismatch: "+k)
            a = stack.enter_context(zipfile.ZipFile(path))
            members=a.namelist()
            if len(set(members))!=len(members) or sum(i.file_size for i in a.infolist())>MAX_ARCHIVE or a.testzip() is not None:
                raise ValueError("Archive member, size or CRC mismatch: "+k)
            z[k]=a
        x,w,r=(json.loads(z[k].read("receipt.json")) for k in ("xema","wind","era5"))
        if any(v.get("operational") is not False for v in (x,w,r)) or w["source_sha256"]!=FILES["xema"][1]:
            raise ValueError("Receipt provenance mismatch")
        start=START.replace(tzinfo=timezone.utc)
        valid=[(start+timedelta(hours=i)).isoformat() for i in range(1,13)]
        if (r["status"]!="CAPTURED" or r["source_product"]!="ERA5T_PRELIMINARY_BY_METADATA"
                or r["validity_utc"]!=valid or r["interval_utc"]!=[start.isoformat(),valid[-1]]
                or w["interval_utc"]!=["2026-11-09T00:00:00Z","2026-11-09T12:00:00Z"]):
            raise ValueError("Unexpected forcing interval")
        if len(r["raw_objects"])!=30:
            raise ValueError("Incomplete ERA5T object inventory")
        before=z["era5"].read("raw/.zmetadata")
        if before!=z["era5"].read("raw/.zmetadata-after") or digest(before)!=r["metadata_sha256"]:
            raise ValueError("Consolidated metadata mismatch")
        for name,obj in r["raw_objects"].items():
            raw=z["era5"].read("raw/"+name)
            if len(raw)!=obj["bytes"] or digest(raw)!=obj["sha256"]:
                raise ValueError("ERA5T raw object mismatch")
        for k,v,check in (("xema",x,metadata),("wind",w,verify_meta)):
            raw=z[k].read("variables.json")
            if digest(raw)!=v["metadata_sha256"]:
                raise ValueError("XEMA metadata mismatch")
            check(raw)
        for site,v in x["stations"].items():
            for chunk in v["chunks"]:
                if digest(z["xema"].read(chunk["file"]))!=chunk["sha256"]:
                    raise ValueError("Frozen observation member mismatch")
        for site,v in w["stations"].items():
            if digest(z["wind"].read(site+".json"))!=v["sha256"]:
                raise ValueError("Frozen wind member mismatch")
        a=paired(json.loads(z["xema"].read("Z9-20261101.json")),("32","33","35","36","38"))
        b=paired(json.loads(z["wind"].read("Z9.json")),("30",))
        key="surface_thermal_radiation_downwards"
        p=r["points"]["Z9"]
        if (p["grid_lat"],p["grid_lon"])!=(42.25,1.75) or r["variables"][key]["metadata"]["units"]!="J m**-2":
            raise ValueError("Unexpected LW grid or units")
        energy=p["fields"][key]
        lw=p["hourly_mean_w_m2"][key]
        if len(energy)!=12 or len(lw)!=12 or any(not math.isclose(e/3600,v,rel_tol=0,abs_tol=1e-10) for e,v in zip(energy,lw)):
            raise ValueError("LW conversion mismatch")
        if a[LABELS[0],"38"]!=5 or x["snow_depth_source_unit"]!="cm":
            raise ValueError("Unexpected initial observed depth")
        rows=[(a[t,"32"],a[t,"33"],b[t,"30"],a[t,"36"],lw[i//2],a[t,"35"]) for i,t in enumerate(LABELS)]
        validate(rows)
        return rows


def validate(rows):
    if len(rows)!=24 or any(len(row)!=6 or not all(math.isfinite(x) for x in row) for row in rows):
        raise ValueError("Incomplete forcing")
    if any(not (-50<t<50 and 0<rh<=100 and 0<=u<=100 and 0<=sw<=1500 and 0<=lw<=1000 and rain==0)
           for t,rh,u,sw,lw,rain in rows):
        raise ValueError("Invalid forcing or unsupported precipitation")


def flux(t,rh,u,ts,p,c):
    pa=p*100
    ea=611.2*math.exp(17.67*t/(t+243.5))*rh/100
    es=611.2*math.exp(22.46*ts/(ts+272.62))
    rho=(pa-ea)/(287.05*(t+273.15))+ea/(461.5*(t+273.15))
    def q(e):
        return .622*e/(pa-.378*e)
    return rho*1005*c*u*(t-ts),rho*c*u*(q(ea)-q(es))


def simulate(rows,swe,t0,alpha,c,cap,dt):
    validate(rows)
    if (dt not in STEPS or not all(math.isfinite(x) for x in (swe,t0,alpha,c,cap))
            or swe<=0 or not -50<=t0<=0 or not 0<=alpha<=1 or not 0<c<=.01 or not 0<=cap<1):
        raise ValueError("Invalid scenario")
    m=swe
    e0=e=swe*CI*t0
    totals={k:0. for k in ("melt","refreeze","drain","vapor","rain","heat","vapor_adv","rain_enthalpy")}
    status="COMPLETE"
    bracket=None
    for sec in range(0,DURATION,dt):
        t,rh,u,sw,lw,_=rows[sec//1800]
        ice,liq,ts=state(m,e)
        h,mdot=flux(t,rh,u,ts,800.,c)
        nonlatent=(1-alpha)*sw+.99*(lw-SIGMA*(ts+273.15)**4)+h
        dm=mdot*dt
        # Guard the shared kernel domain before the step, with its exact phase convention.
        dl=(max(dm,-liq) if dm<0 else dm) if liq>0 else 0.
        di=dm-dl
        mn=m+dm
        en=e+nonlatent*dt+LV*dl+LS*di+LF*dl+CI*ts*di
        if mn<=0 or ice+di<=0:
            status="VAPOR_DEPLETION_BOUNDARY"
            bracket=[sec,sec+dt]
            break
        if en>=mn*LF:
            status="MELT_DOMAIN_BOUNDARY"
            bracket=[sec,sec+dt]
            break
        m,e,d=advance(m,e,nonlatent,dm,0.,0.,cap,dt)
        for k in totals:
            totals[k]+=d[k]
    ice,liq,ts=state(m,e)
    return {"status":status,"boundary_bracket_s":bracket,"last_completed_s":bracket[0] if bracket else DURATION,
            "last_ice_kg_m2":ice,"last_liquid_kg_m2":liq,"last_swe_kg_m2":m,"last_temp_c":ts,**totals,
            "mass_residual":m-swe-totals["vapor"]-totals["rain"]+totals["drain"],
            "energy_residual":e-e0-totals["heat"]-totals["vapor_adv"]-totals["rain_enthalpy"]+LF*totals["drain"]}


def run(root):
    rows=forcing(root)
    out={}
    checks={"max_mass_residual":0.,"max_energy_residual":0.,"max_final_swe_difference_complete":0.,
            "max_boundary_midpoint_difference_s":0.}
    counts={}
    for rho in (100,200,300,400):
        d=counts[str(rho)]={"scenarios":0,"both_complete":0,"both_melt_boundary":0,"mixed_status":0,"other":0}
        for t0 in (-5.,0.):
            for alpha in (.5,.8,.9):
                for c in (.001,.002,.004):
                    for cap in (.02,.05):
                        a,b=(simulate(rows,.05*rho,t0,alpha,c,cap,dt) for dt in STEPS)
                        key=f"rho={rho};t0={t0:g};alpha={alpha:g};c={c:g};cap={cap:g}"
                        out[key]={"300s":a,"120s":b}
                        d["scenarios"]+=1
                        if a["status"]==b["status"]=="COMPLETE":
                            d["both_complete"]+=1
                            checks["max_final_swe_difference_complete"]=max(checks["max_final_swe_difference_complete"],abs(a["last_swe_kg_m2"]-b["last_swe_kg_m2"]))
                        elif a["status"]==b["status"]=="MELT_DOMAIN_BOUNDARY":
                            d["both_melt_boundary"]+=1
                            checks["max_boundary_midpoint_difference_s"]=max(checks["max_boundary_midpoint_difference_s"],abs(statistics.mean(a["boundary_bracket_s"])-statistics.mean(b["boundary_bracket_s"])))
                        elif a["status"]!=b["status"]:
                            d["mixed_status"]+=1
                        else:
                            d["other"]+=1
                        for v in (a,b):
                            checks["max_mass_residual"]=max(checks["max_mass_residual"],abs(v["mass_residual"]))
                            checks["max_energy_residual"]=max(checks["max_energy_residual"],abs(v["energy_residual"]))
    return {"schema":"geo05-cadi-dynamic-enthalpy/1","operational":False,"actual_melt":None,"actual_swe":None,"actual_runoff":None,
            "source_sha256":{k:v[1] for k,v in FILES.items()},"steps_s":STEPS,"counts_by_density":counts,"checks":checks,"scenarios":out,
            "assumptions":["Initial observed depth 50 mm; prescribed density, temperature, albedo, neutral C, pressure 800 hPa, ground flux zero.",
                "Observed SH T/RH/wind/GHI constant per interval; ERA5T LW constant per hour. Grid LW is not observed locally.",
                "No solid precipitation or redistribution; homogeneous equilibrium; instantaneous drainage.",
                "Stop before terminal step crossing ice depletion; report bracket, not actual melt time or final state beyond domain.",
                "Pinned receipt values previously independently decoded; raw objects checked here, no new data requests."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"counts":d["counts_by_density"],"checks":d["checks"],
                      "reference":d["scenarios"]["rho=200;t0=0;alpha=0.8;c=0.002;cap=0.05"]}))
