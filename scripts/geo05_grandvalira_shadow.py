#!/usr/bin/env python3
"""Paired direct-beam terrain shadow sensitivity for archived Grandvalira forcing."""
import argparse
import json
import math
import zipfile
from datetime import timedelta
from pathlib import Path

from alp_microclimate import utc, finite
from geo05_grandvalira_native_coverage import verify_plan, sha
from geo05_grandvalira_forcing import forcing
from geo05_grandvalira_solar import relief, transpose

RADII=(5000,10000)
BEAMS=(.5,1.)
GROUND=.8
METHODS=("linear","upper_bracket")
EXPECTED_AZ=list(range(0,360,5))


def horizon_at(angles, az, method):
    if len(angles)!=72 or not finite(az) or method not in METHODS:
        raise ValueError("Invalid horizon request")
    x=(az%360)/5
    i=int(x); w=x-i
    a,b=angles[i],angles[(i+1)%72]
    if not finite(a) or (w and not finite(b)):
        return None
    if not w:
        return a
    return (1-w)*a+w*b if method=="linear" else max(a,b)


def solar_terms(s,t,hr):
    """Same solar vector convention as unshadowed replay; direct projection only."""
    phi,beta,asp=map(math.radians,(s["lat"],s["slope"],s["aspect"]))
    h=base=0.
    projected={f"{r}_{m}":0. for r in RADII for m in METHODS}
    valid={k:True for k in projected}
    for i in range(12):
        d=t-timedelta(minutes=57.5-5*i)
        g=2*math.pi/365*(d.timetuple().tm_yday-1+(d.hour+d.minute/60-12)/24)
        eq=229.18*(.000075+.001868*math.cos(g)-.032077*math.sin(g)-.014615*math.cos(2*g)-.040849*math.sin(2*g))
        dec=.006918-.399912*math.cos(g)+.070257*math.sin(g)-.006758*math.cos(2*g)+.000907*math.sin(2*g)-.002697*math.cos(3*g)+.00148*math.sin(3*g)
        a=math.radians((d.hour*60+d.minute+d.second/60+eq+4*s["lon"])/4-180)
        east=-math.cos(dec)*math.sin(a)
        north=math.cos(phi)*math.sin(dec)-math.sin(phi)*math.cos(dec)*math.cos(a)
        up=math.sin(phi)*math.sin(dec)+math.cos(phi)*math.cos(dec)*math.cos(a)
        if up<=0:
            continue
        h+=up
        inc=max(0.,up*math.cos(beta)+math.sin(beta)*(north*math.cos(asp)+east*math.sin(asp)))
        base+=inc
        if not inc:
            continue
        az=math.degrees(math.atan2(east,north))%360
        el=math.degrees(math.asin(min(1.,up)))
        for r in RADII:
            for m in METHODS:
                key=f"{r}_{m}"
                angle=horizon_at(hr[str(r)]["horizon_deg"],az,m)
                if angle is None:
                    valid[key]=False
                elif el>angle:
                    projected[key]+=inc
    return h/12,base/12,{k:v/12 if valid[k] else None for k,v in projected.items()}


def paired(ghi,slope,terms,beam):
    h,base,shaded=terms
    u=transpose(ghi,slope,(h,base),beam,GROUND)
    if u is None or any(v is None for v in shaded.values()):
        return None
    values={"unshadowed":u}
    for k,v in shaded.items():
        w=transpose(ghi,slope,(h,v),beam,GROUND)
        if w is None or w>u+1e-8:
            raise ValueError("Invalid shadow projection")
        values[k]=w
    return values


def evaluate(forcing_zip, thermal_zip, horizon_zip, terrain):
    with zipfile.ZipFile(forcing_zip) as nz,zipfile.ZipFile(thermal_zip) as tz,zipfile.ZipFile(horizon_zip) as hz:
        if any(z.testzip() is not None for z in (nz,tz,hz)):
            raise ValueError("CRC mismatch")
        rec=json.loads(nz.read("receipt.json"))
        raw=tz.read("thermal-plan.json")
        groups=verify_plan(raw,rec)
        assets=[s for ss in groups.values() for s in ss if s["kind"]=="cannon"]
        if len(assets)!=573:
            raise ValueError("Unexpected cannon inventory")
        terrain_sha=relief(terrain,assets)
        horizons=json.loads(hz.read("horizons.json"))
        if horizons["source_sha256"]["terrain"]!=terrain_sha or horizons["azimuth_deg"]!=EXPECTED_AZ or horizons["radii_m"]!=list(RADII):
            raise ValueError("Horizon provenance mismatch")
        hr={s["osm_id"]:s for s in horizons["assets"]}
        if len(hr)!=len(horizons["assets"]) or set(hr)!={s["osm_id"] for s in assets}:
            raise ValueError("Horizon inventory mismatch")
        for s in assets:
            row=hr[s["osm_id"]]
            if any(abs(s[k]-row[k])>1e-7 for k in ("lat","lon")) or abs(s["z_m"]-row["archived_relief_z_m"])>1e-7:
                raise ValueError("Horizon coordinate mismatch")
            a,b=(row["radii"][str(r)]["horizon_deg"] for r in RADII)
            if len(a)!=72 or len(b)!=72 or any(v is not None and (not finite(v) or not 0<=v<=90) for v in a+b):
                raise ValueError("Invalid horizon values")
            if any(finite(x) and finite(y) and x>y+1e-9 for x,y in zip(a,b)):
                raise ValueError("Radius monotonicity failed")
        times=[utc(rec["start_utc"])+timedelta(hours=i) for i in range(rec["hours"])]
        geo={s["id"]:[solar_terms(s,t,hr[s["osm_id"]]["radii"]) for t in times] for s in assets}
        keys=["unshadowed"]+[f"{r}_{m}" for r in RADII for m in METHODS]
        out={"schema":"geo05-grandvalira-shadow/1","operational":False,
             "source_sha256":{"forcing":sha(forcing_zip.read_bytes()),"thermal":sha(thermal_zip.read_bytes()),
             "horizons":sha(horizon_zip.read_bytes()),"plan":sha(raw),"terrain":terrain_sha},
             "start_utc":rec["start_utc"],"hours":len(times),"cannons":len(assets),"ground_albedo":GROUND,
             "models":{},"longwave":None,"actual_melt":None,
             "limitations":["Direct beam shadow only; diffuse and ground reflection unchanged",
                 "Hourly GHI mean, constant beam scenario; no observed direct/diffuse partition",
                 "Five-degree linear or upper-bracket approximation, not rigorous horizon bounds",
                 "Identical support within each beam scenario, no area-weighted domain energy"]}
        for model,m in rec["models"].items():
            stats={str(b):{"known":0,"positive_ghi_known":0,"affected":{k:0 for k in keys[1:]},
                "sample_energy_sum_mj_m2":{k:0. for k in keys}} for b in BEAMS}
            for cell,ss in groups.items():
                c=m["cells"].get(cell,{})
                if "response_sha256" not in c:
                    continue
                payload=nz.read(f"{model}-{cell.replace(':','-')}.json")
                if sha(payload)!=c["response_sha256"]:
                    raise ValueError("Response digest mismatch")
                row=json.loads(payload)
                if row.get("utc_offset_seconds")!=0:
                    raise ValueError("Non UTC response")
                axis=[utc(t) for t in row["hourly"]["time"]]
                if axis!=sorted(set(axis)):
                    raise ValueError("Invalid time axis")
                idx={t:i for i,t in enumerate(axis)}
                for j,t in enumerate(times):
                    if t not in idx:
                        continue
                    ghi=forcing(row,model,"shortwave_radiation",idx[t])
                    for s in ss:
                        if s["kind"]!="cannon":
                            continue
                        for b in BEAMS:
                            p=paired(ghi,s["slope"],geo[s["id"]][j],b)
                            if p is None:
                                continue
                            acc=stats[str(b)]
                            acc["known"]+=1
                            acc["positive_ghi_known"]+=int(ghi>0)
                            for k,v in p.items():
                                acc["sample_energy_sum_mj_m2"][k]+=v*.0036
                                if k!="unshadowed":
                                    acc["affected"][k]+=int(v<p["unshadowed"]-1e-8)
            for acc in stats.values():
                energy=acc["sample_energy_sum_mj_m2"]
                u=energy["unshadowed"]
                acc["relative_reduction"]={k:1-energy[k]/u if u>0 else None for k in keys[1:]}
                if not acc["known"]:
                    acc["sample_energy_sum_mj_m2"]=acc["affected"]=None
            out["models"][model]={"expected_cannon_hours":len(assets)*len(times),"beam_scenarios":stats}
        return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("forcing-zip","thermal-zip","horizon-zip","terrain","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    d=evaluate(a.forcing_zip,a.thermal_zip,a.horizon_zip,a.terrain)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(d["models"]))


if __name__=="__main__":
    main()
