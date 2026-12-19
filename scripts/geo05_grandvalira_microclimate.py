#!/usr/bin/env python3
"""Offline Grandvalira cold-pool and fixed-lapse sensitivity; not an operational forecast."""
import argparse
import json
import math
import statistics
import zipfile
from datetime import timedelta
from pathlib import Path

from alp_microclimate import interpolate, finite, utc, wet_bulb_psychro, dew
from geo05_grandvalira_native_coverage import sha, verify_plan, sample_column
from geo05_microclima import enfriamiento_micro, sol_bajo, factor_viento

SCENARIOS = {"neutral": (0.,0.), "calm_moderate": (1.,0.),
             "calm_strong": (2.,0.), "breeze_moderate": (1.,4.),
             "windy_moderate": (1.,8.)}
THRESHOLDS = (-2, -4)
DURATIONS = (4, 6, 8)


def corrected(value, tpi, night, coefficient, asset_wind):
    if value is None:
        return None
    d = enfriamiento_micro(coefficient, tpi, asset_wind, night)
    t = value["t_c"] - d
    return wet_bulb_psychro(t, min(t,value["td_c"]), value["p_hpa"])


def fixed_lapse(value, surface, z):
    if value is None:
        return None
    h,t,td,_,_ = surface
    rh = 100*math.exp(17.62*td/(243.12+td)-17.62*t/(243.12+t))
    target = t - .0065*(z-h)
    d = dew(target,min(100.,rh))
    return wet_bulb_psychro(target,d,value["p_hpa"]) if d is not None else None


def longest(values, threshold):
    best=run=0
    for v in values:
        run=run+1 if finite(v) and v<=threshold else 0
        best=max(run,best)
    return best


def summarize(base, candidate):
    if len(base)!=len(candidate) or any(len(a)!=len(b) for a,b in zip(base,candidate)):
        raise ValueError("Axis mismatch")
    if any(finite(x)!=finite(y) for a,b in zip(base,candidate) for x,y in zip(a,b)):
        raise ValueError("Sensitivity changed native support")
    pairs=[(x,y) for a,b in zip(base,candidate) for x,y in zip(a,b) if finite(x)]
    if not pairs:
        return None
    d=[y-x for x,y in pairs]
    return {"known":len(pairs),"mean_tw_delta_c":statistics.mean(d),
            "mean_abs_delta_c":statistics.mean(map(abs,d)),"max_abs_delta_c":max(map(abs,d)),
            "max_cooling_tw_c":max(-v for v in d),
            "thresholds":{str(k):{"cold_hours":sum(y<=k for x,y in pairs),
                "new_cold_hours":sum(y<=k<x for x,y in pairs),
                "classification_changes":sum((x<=k)!=(y<=k) for x,y in pairs),
                "cannons_with_confirmed_run":{str(h):sum(longest(row,k)>=h for row in candidate)
                                             for h in DURATIONS}} for k in THRESHOLDS}}


def evaluate(native_zip, thermal_zip):
    with zipfile.ZipFile(native_zip) as nz, zipfile.ZipFile(thermal_zip) as tz:
        if nz.testzip() is not None or tz.testzip() is not None:
            raise ValueError("CRC mismatch")
        receipt=json.loads(nz.read("receipt.json"))
        raw=tz.read("thermal-plan.json")
        groups=verify_plan(raw,receipt)
        assets=[s for ss in groups.values() for s in ss if s["kind"]=="cannon"]
        if len(assets)!=573 or any(not finite(s["tpi"]) or not finite(s["rad21dic"]) for s in assets):
            raise ValueError("Frozen terrain inventory mismatch")
        last=max(utc(c["acquired_utc"]) for m in receipt["models"].values()
                 for c in m["cells"].values() if "acquired_utc" in c)
        start=last.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1)
        times=[start+timedelta(hours=i) for i in range(72)]
        out={"source_sha256":{"native":sha(native_zip.read_bytes()),"thermal":sha(thermal_zip.read_bytes()),"plan":sha(raw)},
             "kind":"ARCHIVED_CONDITIONAL_SENSITIVITY","operational":False,
             "start_utc":start.isoformat(),"hours":72,"cannons":len(assets),"scenarios":SCENARIOS,
             "terrain":{"negative_tpi":sum(s["tpi"]<0 for s in assets),
                        "tpi_min_m":min(s["tpi"] for s in assets),"tpi_max_m":max(s["tpi"] for s in assets),
                        "potential_radiation_dec21_mj_m2":{"min":min(s["rad21dic"] for s in assets),
                         "median":statistics.median(s["rad21dic"] for s in assets),"max":max(s["rad21dic"] for s in assets)},
                        "sx_hypothetical_speed_factor":{k:{"min":min(factor_viento(s["sx"],v)[0] for s in assets),
                         "max":max(factor_viento(s["sx"],v)[0] for s in assets)} for k,v in
                         {"N":0.,"NW":315.,"W":270.,"S":180.}.items()}},
             "models":{},"limitations":["Hypothetical asset wind only, no observed or forecast wind in archive",
                      "Uncalibrated TPI correction, approximate solar geometry; no actual energy flux",
                      "No production, opening probability, or skill claim"]}
        for model, record in receipt["models"].items():
            allowed=(record.get("requested_cycle") and record.get("requested_cycle")==record.get("cycle_after")
                     and record["status"] in ("CAPTURED_UNATTESTED","UNKNOWN_NO_VERTICAL_COVERAGE"))
            columns={}
            for cell in groups:
                c=record["cells"].get(cell,{})
                if not allowed or "response_sha256" not in c:
                    continue
                payload=nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(payload)!=c["response_sha256"]:
                    raise ValueError("Response hash mismatch")
                row=json.loads(payload)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("Non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("Invalid source axis")
                idx={t:i for i,t in enumerate(axis)}
                columns[cell]={t:sample_column(row,model,idx[t]) for t in times if t in idx}
            values={k:[] for k in (*SCENARIOS,"fixed_lapse")}
            base=[]
            for s in assets:
                series={k:[] for k in values}
                neutral=[]
                for t in times:
                    pts=columns.get(s["cell"],{}).get(t,[])
                    z=s["z_m"]+2
                    v=interpolate(pts,z)
                    if v is not None and not finite(v["tw_c"]):
                        v=None
                    neutral.append(v["tw_c"] if v else None)
                    night=sol_bajo(s["lat"],s["lon"],t.isoformat())
                    for k,(a,w) in SCENARIOS.items():
                        series[k].append(corrected(v,s["tpi"],night,a,w))
                    series["fixed_lapse"].append(fixed_lapse(v,pts[0] if pts else None,z))
                base.append(neutral)
                for k in values:
                    values[k].append(series[k])
            out["models"][model]={"known":sum(finite(v) for row in base for v in row),
                  "expected":len(assets)*len(times),
                  "scenarios":{k:summarize(base,v) for k,v in values.items()}}
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("native-zip","thermal-zip","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    result=evaluate(a.native_zip,a.thermal_zip)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v["known"] for k,v in result["models"].items()}))


if __name__=="__main__":
    main()
