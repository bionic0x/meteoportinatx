#!/usr/bin/env python3
"""Frozen three-hour IFS radiative sensitivity; not an actual snow energy balance."""
import argparse
import json
import math
import statistics
import zipfile
from pathlib import Path

from alp_microclimate import finite
from geo05_grandvalira_native_coverage import sha
from geo05_grandvalira_partition import radiation, classify, FIELDS, TIMES
from geo05_grandvalira_partition_replay import FILES, read_row, flux
from geo05_grandvalira_shadow import solar_terms, RADII, EXPECTED_AZ

SIGMA=5.670374419e-8
EPS=.99
NATIVE=("grandvalira-native-decoded-50484955862.zip","eba806a7f606f0c48ca82ffd9128b223d573acffab6e62bc3fd646b280039175")
ALBEDOS=(.6,.8,.9)
SNOW_T=(-10,-5,0)
TERRAIN_T=(-10,0)
MODEL="ecmwf_ifs025"
INTERVAL=["2026-12-18T15:00:00Z","2026-12-18T18:00:00Z"]


def blackbody(t):
    if not finite(t) or t<=-273.15:
        raise ValueError("Invalid temperature")
    return SIGMA*(t+273.15)**4


def net(sw,lw,sky,alpha,ts,tt,eps=EPS):
    if not all(finite(x) for x in (sw,lw,sky,alpha,ts,tt,eps)) or min(sw,lw)<0 or not all(0<=x<=1 for x in (sky,alpha,eps)):
        raise ValueError("Invalid radiative scenario")
    incoming=sky*lw+(1-sky)*blackbody(tt)
    return (1-alpha)*sw+eps*(incoming-blackbody(ts))


def stats(v):
    return {"count":len(v),"min":min(v),"median":statistics.median(v),"max":max(v),
            "positive":sum(x>0 for x in v)} if v else None


def grid_diagnostic(point,assets):
    a,b=point["steps"]["9"],point["steps"]["12"]
    # Exact mean T^4 for a hypothetical linear Kelvin trajectory.
    if not all(finite(x["skt"]) and 180<=x["skt"]<=330 and finite(x["asn"]) and 0<=x["asn"]<=1 for x in (a,b)):
        raise ValueError("Invalid native endpoint")
    alpha=(a["asn"]+b["asn"])/2
    emission=SIGMA*sum(a["skt"]**(4-i)*b["skt"]**i for i in range(5))/5
    sw,lw=(point["interval_mean_w_m2"][k] for k in ("ssrd","strd"))
    q=(1-alpha)*sw+EPS*(lw-emission)
    return {"lat":point["lat"],"lon":point["lon"],"asset_count":len(assets),
            "native_sw":sw,"native_lw":lw,"mean_albedo_scenario":alpha,
            "mean_blackbody_emission_linear_skin":emission,
            "net_horizontal_scenario_w_m2":q,"net_horizontal_scenario_mj_m2":q*.0108,
            "skin_c":[a["skt"]-273.15,b["skt"]-273.15],
            "slope_sw":stats([x["shortwave_mean"] for x in assets])}


def run(root):
    sources={**FILES,"native":NATIVE}
    z={}
    try:
        for k,(name,digest) in sources.items():
            p=root/name
            if sha(p.read_bytes())!=digest:
                raise ValueError("Archive digest mismatch "+k)
            z[k]=zipfile.ZipFile(p)
            if z[k].testzip() is not None:
                raise ValueError("CRC mismatch "+k)
        load=lambda k,name:json.loads(z[k].read(name))
        native=load("native","decoded.json")
        old=load("forcing","receipt.json")
        new=load("partition","receipt.json")
        if native["source_sha256"]["partition"]!=FILES["partition"][1] or native["interval_utc"]!=INTERVAL or native["cycle_utc"]!="2026-12-18T06:00:00Z":
            raise ValueError("Native provenance mismatch")
        if any(native["metadata"][f"{step}:{param}"]["stepType"]!="accum" or native["metadata"][f"{step}:{param}"]["startStep"]!=0 or native["metadata"][f"{step}:{param}"]["endStep"]!=step for param in ("strd","ssrd") for step in (9,12)):
            raise ValueError("Invalid accumulation interval")
        raw=z["thermal"].read("thermal-plan.json")
        plan=json.loads(raw)
        hz=load("horizons","horizons.json")
        sky=load("sky","tilted-sky.json")
        if sha(raw)!=old["plan_sha256"] or new["plan_sha256"]!=old["plan_sha256"] or new["source_sha256"]!=FILES["forcing"][1] or old["models"][MODEL]["requested_cycle"]!=new["models"][MODEL]["requested_cycle"] or new["models"][MODEL]["requested_cycle"]!="2026-12-18T06:00Z":
            raise ValueError("Plan/cycle mismatch")
        if any(sky["source_sha256"][k]!=FILES[k][1] for k in ("forcing","thermal","horizons")) or sky["source_sha256"]["terrain"]!=hz["source_sha256"]["terrain"] or sky["source_sha256"]["plan"]!=sha(raw):
            raise ValueError("Geometry provenance mismatch")
        if hz["azimuth_deg"]!=EXPECTED_AZ or hz["radii_m"]!=list(RADII):
            raise ValueError("Invalid horizon axes")
        hs={a["osm_id"]:a for a in hz["assets"]}
        vs={a["osm_id"]:a for a in sky["geometry"]["assets"]}
        points={(a["lat"],a["lon"]):a for a in native["points"].values()}
        samples=[s for s in plan["samples"] if s["kind"]=="cannon"]
        if len(samples)!=573 or len(hs)!=573 or len(vs)!=573 or set(hs)!=set(vs) or set(hs)!={s["osm_id"] for s in samples} or set(points)!={(42.5,1.5),(42.5,1.75)}:
            raise ValueError("Inventory mismatch")
        assets=[]
        missing=[]
        rows={}
        for s in samples:
            k=s["osm_id"]
            h,v=hs[k],vs[k]
            if any(abs(s[q]-h[q])>1e-7 for q in ("lat","lon")) or abs(s["z_m"]-h["archived_relief_z_m"])>1e-7:
                raise ValueError("Asset mismatch")
            for radius in RADII:
                a=h["radii"][str(radius)]["horizon_deg"]
                if len(a)!=72 or any(not finite(x) or not 0<=x<=90 for x in a):
                    raise ValueError("Missing horizon")
            c=s["cell"]
            if c not in rows:
                rows[c]=(read_row(z["forcing"],old,MODEL,c),read_row(z["partition"],new,MODEL,c))
            o,p=rows[c]
            if o is None or p is None:
                missing.append(k)
                continue
            ro,io=o
            rp,ip=p
            if any(not finite(ro.get(q)) or not finite(rp.get(q)) or abs(ro[q]-rp[q])>1e-6 for q in ("latitude","longitude","elevation")):
                missing.append(k)
                continue
            grid=(rp["latitude"],rp["longitude"])
            if grid not in points:
                missing.append(k)
                continue
            lw=points[grid]["interval_mean_w_m2"]["strd"]
            s.update(slope=v["slope_deg"],aspect=v["aspect_deg"])
            vals=[]
            for t in TIMES[:3]:
                if t not in io or t not in ip:
                    break
                f=[radiation(rp,MODEL,ip[t],q) for q in FIELDS]
                og=radiation(ro,MODEL,io[t],FIELDS[0])
                if classify(*f)!="PASS" or og is None or abs(og-f[0])>.01:
                    break
                a=flux(*f,solar_terms(s,t,h["radii"]),v)
                if a is None:
                    break
                vals.append(a[2])
            if len(vals)!=3:
                missing.append(k)
                continue
            assets.append({"osm_id":k,"grid":list(grid),"shortwave_mean":sum(vals)/3,
                           "sky":v["visible_view"]["5000_linear"],"longwave_grid_mean":lw})
        scenarios={}
        for a in ALBEDOS:
            for ts in SNOW_T:
                for tt in TERRAIN_T:
                    scenarios[f"alpha={a};snow={ts};terrain={tt}"]=stats([net(x["shortwave_mean"],x["longwave_grid_mean"],x["sky"],a,ts,tt) for x in assets])
        grids={str(lon):grid_diagnostic(p,[x for x in assets if x["grid"]==[lat,lon]]) for (lat,lon),p in points.items()}
        return {"schema":"geo05-radiative-interval-scenario/1","operational":False,
                "interval_utc":INTERVAL,"source_sha256":{k:x[1] for k,x in sources.items()},
                "expected_cannons":len(samples),"known_cannons":len(assets),"missing_cannons":missing,
                "emissivity_scenario":EPS,"grid_diagnostics":grids,"scenarios_w_m2":scenarios,
                "assets":assets,"actual_melt":None,"actual_snow_state":None,
                "limitations":["Grid longwave interval mean; isotropic sky; terrain effective blackbody brightness scenarios",
                  "Fixed local snow temperature/albedo scenarios, not measurements",
                  "No turbulent, ground, rain heat, cold content or mass balance; positive radiative energy is not melt",
                  "No hour-by-hour longwave or extrapolation"]}
    finally:
        for a in z.values():
            a.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    d=run(a.root)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in d.items() if k!="assets"}))
