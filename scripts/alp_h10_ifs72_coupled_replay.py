"""IFS72 conditional atmosphere-snow replay from externally verified receipts."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_h10_atmosphere_snow import advance
from alp_surface_energy import Pack, CI, LF, finite

CYCLE="2026-12-18T06:00:00Z"
CELL=[42.5,2.]
ANCHOR="f9ab43628034cee2c091ce66e9e1eb67e1a843bd1ed96f41079e8d5a4ce02863"
INDEX_ANCHOR="608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337"
LEADS=tuple(range(0,73,3))
PARAMS={"2t":(167,"K","heightAboveGround",2,193.15,323.15),
        "2d":(168,"K","heightAboveGround",2,173.15,323.15),
        "sp":(134,"Pa","surface",0,30000,110000),
        "10u":(165,"ms**-1","heightAboveGround",10,-100,100),
        "10v":(166,"ms**-1","heightAboveGround",10,-100,100)}
TOTALS=("net_j_m2","solid_mass_enthalpy_j_m2","melt_kg_m2","refreeze_kg_m2",
        "runoff_kg_m2","vapor_kg_m2","unallocated_j_m2")
def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def is_digest(x):
    return isinstance(x,str) and re.fullmatch(r"[a-f0-9]{64}",x) is not None

def endpoints(receipt):
    anchor=receipt.get("anchor",{})
    if (receipt.get("schema")!="alp-ifs72-atmospheric-endpoints/1"
            or receipt.get("cycle_utc")!=CYCLE or receipt.get("native_cell")!=CELL
            or receipt.get("operational") is not False
            or anchor.get("status")!="VERIFIED" or anchor.get("field_sha256")!=ANCHOR
            or anchor.get("index_sha256")!=INDEX_ANCHOR):
        raise ValueError("unverified atmospheric identity")
    rows={}
    for key,entry in receipt["leads"].items():
        lead=int(key)
        if str(lead)!=key or lead not in LEADS:
            raise ValueError("invalid lead")
        e=entry.get("endpoint")
        if e is None:
            continue
        if e.get("native_cell")!=CELL or e.get("temporal_support")!="instantaneous_endpoint":
            raise ValueError("endpoint temporal or spatial mismatch")
        if not is_digest(entry.get("index_sha256")):
            raise ValueError("missing index digest")
        if lead and entry.get("index_previously_pinned") is not True:
            raise ValueError("unpinned forecast index")
        fields=entry["fields"]
        if set(fields)!=set(PARAMS) or set(e["source_sha256"])!=set(PARAMS):
            raise ValueError("incomplete endpoint provenance")
        values={}
        for p,(code,unit,kind,level,lo,hi) in PARAMS.items():
            f=fields[p]
            d=f["decoded"]
            m=d["metadata"]
            v=d["value"]
            if (f.get("status")!="DECODED" or not is_digest(f.get("sha256"))
                    or f["sha256"]!=d["sha256"] or e["source_sha256"][p]!=d["sha256"]
                    or d["native_cell"]!=CELL or not finite(v) or not lo<=v<=hi
                    or m["shortName"]!=p or m["paramId"]!=code or m["centre"]!="ecmf"
                    or m["dataDate"]!=20261218 or m["dataTime"]!=600
                    or m["typeOfLevel"]!=kind or m["level"]!=level
                    or m["stepType"]!="instant" or m["stepUnits"]!=1
                    or m["startStep"]!=lead or m["endStep"]!=lead
                    or m["units"].replace(" ","")!=unit):
                raise ValueError("inconsistent native atmospheric field")
            values[p]=v
        x=(values["2t"]-273.15,values["2d"]-273.15,values["sp"]/100,
           values["10u"],values["10v"])
        if x[1]>x[0] or math.hypot(*x[3:])>100:
            raise ValueError("invalid atmospheric state")
        claimed=tuple(e[k] for k in ("air_c","dewpoint_c","pressure_hpa","u10_ms","v10_ms"))
        if any(not finite(v) or abs(v-w)>1e-8 for v,w in zip(claimed,x)):
            raise ValueError("endpoint differs from decoded fields")
        if not finite(e["wind_ms"]) or abs(e["wind_ms"]-math.hypot(*x[3:]))>1e-8:
            raise ValueError("wind differs from components")
        rows[lead]=x
    return rows

def interpolate(a,b,fraction):
    if not finite(fraction) or not 0<=fraction<=1:
        raise ValueError("no atmospheric extrapolation")
    t,td,p,u,v=(x+(y-x)*fraction for x,y in zip(a,b))
    return dict(air_c=t,dewpoint_c=td,pressure_hpa=p,wind_ms=math.hypot(u,v))

def simulate(rad,atm,*,swe,t0,albedo,coefficient,dt):
    if (len(rad)!=24 or type(dt) is not int or dt<=0 or DURATION%dt
            or not all(finite(v) for v in (swe,t0,albedo,coefficient))
            or swe<=0 or not -50<=t0<=0 or not 0<=albedo<=1 or not 0<=coefficient<=.02):
        raise ValueError("invalid scenario or duration")
    initial=Pack(swe,0.,-swe*CI*t0)
    state=initial
    total={k:0. for k in TOTALS}
    flux_energy={k:0. for k in ("shortwave","longwave","sensible","latent","ground","rain_heat")}
    elapsed=0
    snapshots=[]
    reason="COMPLETE"
    for i,(sw,lw) in enumerate(rad):
        a,b=atm.get(3*i),atm.get(3*(i+1))
        if a is None or b is None:
            reason="MISSING_ADJACENT_ENDPOINT"
            break
        for offset in range(0,DURATION,dt):
            if state.ice<=0 or state.liquid>0:
                reason="OUTSIDE_DRY_SNOW_DOMAIN"
                break
            if -state.cold/(state.ice*CI)<-50:
                reason="OUTSIDE_TEMPERATURE_DOMAIN"
                break
            forcing=interpolate(a,b,(offset+dt/2)/DURATION)
            try:
                new,ledger=advance(state,**forcing,transfer_coefficient=coefficient,
                                   sw=sw,lw=lw,albedo=albedo,ground=0.,dt=dt)
            except ValueError:
                reason="MODEL_DOMAIN_REJECTED"
                break
            state=new
            elapsed+=dt
            for k in TOTALS:
                total[k]+=ledger[k]
            for k,v in ledger["flux_w_m2"].items():
                flux_energy[k]+=v*dt
            if state.ice<=0 or state.liquid>0 or ledger["melt_kg_m2"]>0:
                reason="DRY_PHASE_BOUNDARY_REACHED"
                break
            if -state.cold/(state.ice*CI)<-50:
                reason="OUTSIDE_TEMPERATURE_DOMAIN"
                break
        snapshots.append({"elapsed_seconds":elapsed,"ice":state.ice,"liquid":state.liquid,
                          "cold_j_m2":state.cold,
                          "bulk_temp_c":-state.cold/(state.ice*CI) if state.ice>0 else None})
        if reason!="COMPLETE":
            break
    mass=swe+total["vapor_kg_m2"]-state.ice-state.liquid-total["runoff_kg_m2"]
    energy=total["net_j_m2"]+total["solid_mass_enthalpy_j_m2"]-(
        initial.cold-state.cold+LF*(total["melt_kg_m2"]-total["refreeze_kg_m2"])+total["unallocated_j_m2"])
    if abs(mass)>1e-7 or abs(energy)>1e-4 or abs(sum(flux_energy.values())-total["net_j_m2"])>1e-4:
        raise ArithmeticError("integrated ledger closure failed")
    return {"dt_seconds":dt,"elapsed_seconds":elapsed,"termination":reason,
            "complete":reason=="COMPLETE" and elapsed==24*DURATION,
            "totals":total,"flux_energy_j_m2":flux_energy,"snapshots":snapshots,
            "mass_residual_kg_m2":mass,"energy_residual_j_m2":energy}

def build(rad_raw,atm_raw,*,rad_sha,atm_sha):
    if digest(rad_raw)!=rad_sha or digest(atm_raw)!=atm_sha:
        raise ValueError("caller-pinned receipt digest mismatch")
    rad=paired(json.loads(rad_raw))
    atm=endpoints(json.loads(atm_raw))
    scenarios={}
    for label,t0,albedo in (("cold",-5.,.8),("colder",-10.,.8)):
        trials=[simulate(rad,atm,swe=100.,t0=t0,albedo=albedo,coefficient=.002,dt=d) for d in (300,120)]
        # Never compare end states at different stopping times.
        same_support=trials[0]["elapsed_seconds"]==trials[1]["elapsed_seconds"] and trials[0]["elapsed_seconds"]>0
        scenarios[label]={"initial_swe":100.,"initial_temp_c":t0,"albedo":albedo,"transfer_coefficient":.002,
                          "trials":trials,"same_end_support":same_support}
    return {"schema":"alp-h10-ifs72-coupled-replay/1","operational":False,"calibrated":False,
            "cycle_utc":CYCLE,"native_cell":CELL,"receipt_sha256":{"radiation":rad_sha,"atmosphere":atm_sha},
            "receipt_authentication":"external archive verification required; caller digest alone is not authentication",
            "complete_atmospheric_endpoints":len(atm),
            "paired_endpoint_intervals":sum(h-3 in atm and h in atm for h in LEADS[1:]),
            "scenarios":scenarios,
            "limitations":["Native interval radiation held fixed; midpoint interpolation of instantaneous T/Td/P/U/V is an explicit hypothesis.",
                           "No extrapolation or restart across missing endpoints. Stop at first dry-phase boundary or unsupported state.",
                           "Bulk equals skin temperature; neutral ice-saturation exchange, no stability correction or wet vapor.",
                           "Initial snow, albedo and transfer coefficient assumed; no ground flux, precipitation, compaction, conduction or snowmaking."]}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("radiation","atmosphere","out"):
        p.add_argument("--"+name,type=Path,required=True)
    for name in ("radiation-sha","atmosphere-sha"):
        p.add_argument("--"+name,required=True)
    a=p.parse_args()
    result=build(a.radiation.read_bytes(),a.atmosphere.read_bytes(),rad_sha=a.radiation_sha,atm_sha=a.atmosphere_sha)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:[{"elapsed_seconds":t["elapsed_seconds"],"termination":t["termination"]} for t in s["trials"]] for k,s in result["scenarios"].items()}))
