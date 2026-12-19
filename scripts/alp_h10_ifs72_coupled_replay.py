"""IFS72 conditional atmosphere-snow replay from externally verified receipts."""
import argparse
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

from alp_h10_ifs72_thermal_feedback import paired, DURATION
from alp_h10_atmosphere_snow import advance
from alp_surface_energy import Pack, CI, LF, finite

CYCLE="2026-12-18T06:00:00Z"
CELL=[42.5,2.]
ANCHOR="f9ab43628034cee2c091ce66e9e1eb67e1a843bd1ed96f41079e8d5a4ce02863"
INDEX_ANCHOR="608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337"
# Identical immutable pins to the acquisition contract in #403.
INDEX_SHA = {
    3: "c454f86ae88e87945418226dde4940da11e917654438956c1677925cad577017",
    6: "25d123495ecb019caba4e2be5a2af89f0a528d03eeeac9575bcc5ac0a873a00d",
    9: "608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337",
    12: "17853ed6103309fa3c8d9e4d5f2b40825aca7221e0c5077ccb681eb6e17173ff",
    15: "e2596b9e03b03786a61ec0cc0bacc9e171672b98234df50a6b7b0cdc12ca5559",
    18: "89ec4194ae1a88c63a0aed4dc93006359983a764d86191caaeea138457923458",
    21: "8427cc7abdeddf72920817bb071ec07aea9c2f5e362d7708a44750f1ab775dff",
    24: "b9e8469d4d3c0b6c6e6670dd1c21bcd3d8476885893ed4d8ec59dc2c0a1cc413",
    27: "7e70e53398be990755eee48464d8306b8d36acd63a02c7244aa256da1a5ff88e",
    30: "f5c0c37187487fe476d9afba0c7e75bb3a0f102778d5e83fe792c51a89fe2ebc",
    33: "db40fd649b17769b3c05ea3e8c69db12d6d83451224f95255ad30989210f90f4",
    36: "092238e8b4919ef831569135398e22a7ffd77736f47f4a148d0af3fa02dd9639",
    39: "51e9e8ce8961c1042cf71cabec57f9efdf549fc0b39a1222598601a7ee45acfd",
    42: "5f64609dd8f052d1c402fe8cb1d00eb23d59c1a7f20eca16f41703cbccb6b37f",
    45: "63fe1805e2e4e3ca8f4f0c1b393ee02ebb3bd600125e770f9728b5d8d22725db",
    48: "877683093913727ceb1396e39d497406f402c5d87f24c151173a77b8c520aa29",
    51: "7688a41f4619308f7e76085170b32514834635f2086f0ff400e27c03dee2660e",
    54: "1f81e6e39d3a57c339a618fd04d0defdeced8142bad7d6b9f85d75b83f900bd8",
    57: "6063555f691fa2649e3632949515620a636fd18acf0cdf3b24f675eced549d54",
    60: "8c8e9ec78dabed214f4f51196ea695b0bbeec01cdd9c1e46fa875ef6fd792be6",
    63: "688f793e0585c6ed9a29ea180f970be5a4f5e09ba2e38db27bb94bb92a219d2d",
    66: "9c2a434fcc0bec20dddf1f836df50f50cd7b74b3c7cb4f1875cf8d2e5030a889",
    69: "ecae01bd874c4da4296905acf844fda7e56633c62b10d693fedf062275a91a9f",
    72: "537717be0acde22fb3508cb7e2613a58fb957ea3d687479d4e420ec85cdd7e4b",
}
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
        if lead and (entry.get("index_previously_pinned") is not True
                     or entry["index_sha256"]!=INDEX_SHA[lead]):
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

def verify_atmosphere_zip(path, expected_sha):
    """Check exact archive bytes and the raw evidence of every admitted endpoint.

    The expected SHA must come from an independently trusted artifact record.
    This checks the captured decoded receipt against raw hashes, not a fresh
    ecCodes decode. Partial captures remain partial.
    """
    raw=path.read_bytes()
    if not is_digest(expected_sha) or digest(raw)!=expected_sha:
        raise ValueError("atmospheric archive digest mismatch")
    with zipfile.ZipFile(path) as z:
        if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:
            raise ValueError("invalid atmospheric archive")
        receipt_raw=z.read("receipt.json")
        receipt=json.loads(receipt_raw)
        admitted=endpoints(receipt)
        if digest(z.read("ecmwf-anchor.index"))!=INDEX_ANCHOR or digest(z.read("ecmwf-anchor.grib2"))!=ANCHOR:
            raise ValueError("anchor raw digest mismatch")
        for lead in admitted:
            entry=receipt["leads"][str(lead)]
            if digest(z.read(f"step{lead}.index"))!=entry["index_sha256"]:
                raise ValueError("raw index mismatch")
            for param,item in entry["fields"].items():
                name=f"step{lead}-{param}.grib2"
                data=z.read(name)
                if (item.get("file")!=name or item.get("bytes")!=len(data)
                        or digest(data)!=item["sha256"] or data[:4]!=b"GRIB"
                        or len(data)<20 or data[7]!=2 or data[-4:]!=b"7777"
                        or int.from_bytes(data[8:16],"big")!=len(data)):
                    raise ValueError("raw atmospheric member mismatch")
    return receipt_raw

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
    p.add_argument("--atmosphere-archive",type=Path)
    p.add_argument("--atmosphere-archive-sha")
    a=p.parse_args()
    if (a.atmosphere_archive is None)!=(a.atmosphere_archive_sha is None):
        p.error("atmosphere archive and its independently pinned SHA are required together")
    atmosphere=a.atmosphere.read_bytes()
    if a.atmosphere_archive is not None:
        if verify_atmosphere_zip(a.atmosphere_archive,a.atmosphere_archive_sha)!=atmosphere:
            raise ValueError("external receipt differs from verified archive")
    result=build(a.radiation.read_bytes(),atmosphere,rad_sha=a.radiation_sha,atm_sha=a.atmosphere_sha)
    result["atmosphere_archive_sha256"]=a.atmosphere_archive_sha
    result["atmosphere_raw_members_verified"]=a.atmosphere_archive is not None
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:[{"elapsed_seconds":t["elapsed_seconds"],"termination":t["termination"]} for t in s["trials"]] for k,s in result["scenarios"].items()}))
