#!/usr/bin/env python3
"""Archived neutral aerodynamic flux sensitivity, not a local snow energy balance."""
import argparse
import json
import math
import zipfile
from collections import Counter
from pathlib import Path

from alp_microclimate import interpolate, utc
from geo05_grandvalira_native_coverage import sample_column, verify_plan, sha
from geo05_grandvalira_forcing import forcing, TIMES

FORCING_SHA = "819d119bef8394cd8c8a48b0e38a67df6edabe670045f56e8ca8284e2dbbe4c4"
THERMAL_SHA = "62ddb360a1d8ee0058317be7e8b59de0cba2b1c44f90f324c700c6d12ce1a5aa"
K = .4
CP = 1005.
RD = 287.05
RV = 461.5
TEMPS = (-10., -5., 0.)
ROUGHNESS = (.0001, .001, .01)


def vapor_water(t):
    return 611.2 * math.exp(17.62*t/(243.12+t))


def vapor_ice(t):
    return 611.2 * math.exp(22.46*t/(272.62+t))


def specific(e, p):
    if not 0 <= e < p:
        raise ValueError("Invalid vapor pressure")
    return .622*e/(p-.378*e)


def flux(t, td, p_hpa, u10, ts, z0):
    """Positive toward surface; neutral transfer only, Ri is a diagnostic proxy."""
    vals = (t, td, p_hpa, u10, ts, z0)
    if not all(type(v) in (float,int) and math.isfinite(v) for v in vals):
        raise ValueError("Missing or nonfinite input")
    if not (-80 <= td <= t <= 50 and 300 <= p_hpa <= 1100 and
            0 <= u10 <= 150 and -60 <= ts <= 0 and 0 < z0 < .1):
        raise ValueError("Input outside sensitivity domain")
    p = 100*p_hpa
    e = vapor_water(td)
    es = vapor_ice(ts) if ts < 0 else vapor_water(ts)
    qa, qs = specific(e,p), specific(es,p)
    rho = (p-e)/(RD*(t+273.15))+e/(RV*(t+273.15))
    # Neutral profiles: wind at 10 m, scalar at 2 m, scalar roughness = z0/10.
    c = K*K/(math.log(10/z0)*math.log(2/(z0/10)))
    u2 = u10*math.log(2/z0)/math.log(10/z0)
    h = rho*CP*c*u10*(t-ts)
    mass = rho*c*u10*(qa-qs)
    latent_heat = 2.834e6 if ts < 0 else 2.501e6
    ri = 9.80665*2*(t-ts)/((t+273.15)*u2*u2) if u2 >= .1 else None
    return {"sensible_w_m2": h, "latent_w_m2": mass*latent_heat,
            "vapor_mass_kg_m2_s": mass, "neutral_coefficient": c,
            "thermal_bulk_ri_proxy": ri}


def stability_factor(ri):
    """Illustrative bulk-Ri sensitivity, not a Monin-Obukhov solver."""
    if type(ri) not in (int, float) or not math.isfinite(ri) or not -.2 <= ri <= .2:
        return None
    return (1+5*ri)**-2 if ri >= 0 else math.sqrt(1-16*ri)


def stability_update(stats, q):
    factor = stability_factor(q["thermal_bulk_ri_proxy"])
    if factor is None:
        stats["excluded"] += 1
        return
    stats["paired"] += 1
    stats["factor_sum"] += factor
    for name in ("sensible_w_m2", "latent_w_m2", "vapor_mass_kg_m2_s"):
        stats["neutral_"+name] += q[name]
        stats["candidate_"+name] += factor*q[name]


def stability_summary(stats, n):
    if stats["paired"]+stats["excluded"] != n:
        raise ValueError("Stability coverage accounting mismatch")
    count = stats["paired"]
    return {k: (v/count if count else None) if k not in ("paired", "excluded") else v
            for k,v in stats.items()}


def evaluate(forcing_zip, thermal_zip, *, stability=False):
    if sha(forcing_zip.read_bytes()) != FORCING_SHA or sha(thermal_zip.read_bytes()) != THERMAL_SHA:
        raise ValueError("Archive SHA-256 mismatch")
    with zipfile.ZipFile(forcing_zip) as nz, zipfile.ZipFile(thermal_zip) as tz:
        if nz.testzip() is not None or tz.testzip() is not None:
            raise ValueError("ZIP CRC mismatch")
        rec = json.loads(nz.read("receipt.json"))
        groups = verify_plan(tz.read("thermal-plan.json"), rec)
        assets = {k:[s for s in ss if s["kind"]=="cannon"] for k,ss in groups.items()}
        if sum(map(len,assets.values())) != 573:
            raise ValueError("Unexpected cannon inventory")
        if rec["hours"] != len(TIMES) or utc(rec["start_utc"]) != TIMES[0]:
            raise ValueError("Unexpected time axis")
        out = {"schema":"geo05-turbulence-sensitivity/1","operational":False,
               "source_sha256":{"forcing":FORCING_SHA,"thermal":THERMAL_SHA},
               "hours":len(TIMES),"cannons":573,"models":{},
               "actual_melt":None,"snow_energy_balance":None,
               "limitations":["Neutral transfer only; no stability correction or calm free convection",
                   "Native cell 10m wind is a proxy at each asset, not a local observation",
                   "Air at asset+2m via existing anchored ALP column; no gap relaxation",
                   "Hypothetical snow temperature and roughness; thermal Ri ignores humidity buoyancy",
                   "At 0C liquid saturation and vaporization convention; ice/liquid phase unknown",
                   "Instantaneous hourly samples; no integration as observed energy"]}
        for model,m in rec["models"].items():
            stats = {f"{ts:g}/{z0:g}":{"known":0,"sum_h":0.,"sum_le":0.,"sum_mass":0.,
                "ri_ge_025":0,"ri_negative":0,"ri_unknown":0} for ts in TEMPS for z0 in ROUGHNESS}
            paired = {key: {"paired":0,"excluded":0,"factor_sum":0.,
                **{prefix+name:0. for prefix in ("neutral_","candidate_")
                   for name in ("sensible_w_m2","latent_w_m2","vapor_mass_kg_m2_s")}}
                for key in stats} if stability else {}
            missing = Counter()
            expected = 573*len(TIMES)
            for cell,ss in assets.items():
                c = m["cells"].get(cell,{})
                if "response_sha256" not in c:
                    missing["missing_response"] += len(ss)*len(TIMES)
                    continue
                raw = nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(raw)!=c["response_sha256"]:
                    raise ValueError("Raw response hash mismatch")
                row=json.loads(raw)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("Non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("Invalid time axis")
                idx={t:i for i,t in enumerate(axis)}
                for t in TIMES:
                    if t not in idx:
                        missing["missing_hour"]+=len(ss)
                        continue
                    i=idx[t]
                    wind=forcing(row,model,"wind_speed_10m",i)
                    if wind is None:
                        missing["missing_wind"]+=len(ss)
                        continue
                    col=sample_column(row,model,i)
                    for s in ss:
                        a=interpolate(col,s["z_m"]+2)
                        if a is None:
                            missing["missing_vertical_profile"]+=1
                            continue
                        try:
                            results={f"{ts:g}/{z0:g}":flux(a["t_c"],a["td_c"],a["p_hpa"],wind,ts,z0)
                                     for ts in TEMPS for z0 in ROUGHNESS}
                        except ValueError:
                            missing["invalid_air_input"]+=1
                            continue
                        for key,q in results.items():
                            v=stats[key]
                            v["known"]+=1
                            v["sum_h"]+=q["sensible_w_m2"]
                            v["sum_le"]+=q["latent_w_m2"]
                            v["sum_mass"]+=q["vapor_mass_kg_m2_s"]
                            ri=q["thermal_bulk_ri_proxy"]
                            v["ri_unknown"]+=int(ri is None)
                            v["ri_ge_025"]+=int(ri is not None and ri>=.25)
                            v["ri_negative"]+=int(ri is not None and ri<0)
                            if stability:
                                stability_update(paired[key], q)
            for key, v in stats.items():
                n=v["known"]
                if n+sum(missing.values())!=expected:
                    raise ValueError("Coverage accounting mismatch")
                if stability:
                    v["stability_paired_means"] = stability_summary(paired[key], n)
                for key,dest in (("sum_h","mean_sensible_w_m2"),("sum_le","mean_latent_w_m2"),
                                 ("sum_mass","mean_vapor_mass_kg_m2_s")):
                    val=v.pop(key)
                    v[dest]=val/n if n else None
            out["models"][model]={"requested_cycle":m.get("requested_cycle"),
                "source_status":m.get("status"),"expected_cannon_hours":expected,
                "missing":dict(missing),"scenarios":stats}
        if stability:
            out["stability_sensitivity"] = {"domain_ri":[-.2,.2],
                "stable_factor":"(1+5Ri)^-2","unstable_factor":"sqrt(1-16Ri)",
                "scope":"Illustrative bulk-Ri proxy multipliers on paired support; not calibrated or a Monin-Obukhov solution"}
        return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("forcing-zip","thermal-zip","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--stability",action="store_true")
    a=p.parse_args()
    d=evaluate(a.forcing_zip,a.thermal_zip,stability=a.stability)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(d["models"]))
