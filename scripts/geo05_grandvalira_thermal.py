#!/usr/bin/env python3
"""Frozen Grandvalira thermal profiles, no extrapolation or operational prediction."""
import argparse
import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import geo05_microclima as gm
import geo05_ax_microclima as ax

ROOT = Path(__file__).resolve().parents[1]
RELIEF = ROOT / "docs/datos/innivacion/osm"
CELL_DEG = 0.04
MAX_GAP_M = 1500.0  # experimental vertical gap guard, not calibrated


def finite(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)


def cell_key(lat, lon):
    return f"{round(lat/CELL_DEG)}:{round(lon/CELL_DEG)}"


def plan(assets, graph, profiles):
    nodes = {n["id"]: n for n in graph["nodes"]}
    if len(nodes) != len(graph["nodes"]):
        raise ValueError("Duplicate graph vertices")
    samples = []
    for a in assets:
        samples.append({"id": "cannon:" + a["id"], "kind": "cannon", "osm_id": a["id"],
                        "lon": a["lon"], "lat": a["lat"], "z_m": a["z"],
                        "tpi": a["tpi"], "sx": a["sx"], "rad21dic": a["rad21dic"]})
    for way, p in sorted(profiles["profiles"].items()):
        pts = p["points"]
        if not pts or not all(finite(q["z_m"]) for q in pts):
            raise ValueError("Incomplete frozen profile")
        # Actual original vertices, not invented or evenly spaced piste points.
        selected = {"low": min(pts, key=lambda q: q["z_m"]),
                    "mid_distance": min(pts, key=lambda q: abs(q["distance_m"]-pts[-1]["distance_m"]/2)),
                    "high": max(pts, key=lambda q: q["z_m"])}
        for role, q in selected.items():
            n = nodes[q["node"]]
            if n["z_m"] != q["z_m"]:
                raise ValueError("Graph/profile elevation mismatch")
            samples.append({"id": f"piste:{way}:{role}", "kind": "piste_sample", "osm_id": way,
                            "role": role, "node": n["id"], "lon": n["lon"], "lat": n["lat"],
                            "z_m": n["z_m"], "distance_m": q["distance_m"]})
    if len({s["id"] for s in samples}) != len(samples):
        raise ValueError("Duplicate sample ID")
    cells = {}
    for s in samples:
        if not all(finite(s[k]) for k in ("z_m","lat","lon")):
            raise ValueError("Invalid sample coordinates")
        k = s["cell"] = cell_key(s["lat"],s["lon"])
        a,b = map(int,k.split(":"))
        cells[k] = {"lat": a*CELL_DEG, "lon": b*CELL_DEG}
    return {"samples": samples, "cells": cells, "cell_method": "request grid, not native model mesh",
            "cell_spacing_deg": CELL_DEG}


def column(loc, i):
    h = loc["hourly"]
    z = loc["elevation"]
    t, td = h["temperature_2m"][i], h["dew_point_2m"][i]
    if not all(map(finite,(z,t,td))) or not -100 <= td <= t <= 60:
        return None
    pts = [(z+2,t,td)]
    for p in gm.NIVELES:
        a,b,c = (h[f"{v}_{p}hPa"][i] for v in ("geopotential_height","temperature","relative_humidity"))
        if not all(map(finite,(a,b,c))) or a <= z+2 or not (-100 <= b <= 60 and 0 < c <= 100):
            continue
        d = gm.td_desde_hr(b,c)
        if not finite(d) or d > b+1e-8:
            continue
        pts.append((a,b,min(b,d)))
    # Pressure levels must be height ordered. Reject inconsistent columns.
    if any(b[0] <= a[0] for a,b in zip(pts,pts[1:])):
        return None
    return pts


def interpolate(pts,z):
    if not pts:
        return None,"invalid_column"
    if z < pts[0][0]:
        return None,"below_surface"
    if z > pts[-1][0]:
        return None,"above_profile"
    for a in pts:
        if z == a[0]:
            return (a[1],a[2]),"exact"
    for a,b in zip(pts,pts[1:]):
        if a[0] < z < b[0]:
            if b[0]-a[0] > MAX_GAP_M:
                return None,"vertical_gap"
            w = (z-a[0])/(b[0]-a[0])
            return (a[1]+w*(b[1]-a[1]),a[2]+w*(b[2]-a[2])),"interpolated"
    return None,"unsupported"


def diagnose(p, weather):
    if weather.get("kind") not in ("SYNTHETIC","SHADOW"):
        raise ValueError("Weather must be explicitly labelled")
    times = weather["times"]
    dates = [datetime.fromisoformat(t) for t in times]
    if not dates or any(t.utcoffset()!=timedelta(0) for t in dates) or any(b-a!=timedelta(hours=1) for a,b in zip(dates,dates[1:])):
        raise ValueError("Expected contiguous UTC hourly axis")
    result = []
    coverage = {}
    for model, locations in weather["models"].items():
        if not isinstance(locations,dict) or not set(locations).issubset(p["cells"]):
            raise ValueError("Unknown request cell")
        columns = {}
        for k,raw in locations.items():
            loc = ax.normalize(raw,times)
            columns[k] = [column(loc,i) for i in range(len(times))] if loc else [None]*len(times)
        coverage[model] = {"valid":0,"total":len(p["samples"])*len(times),"reasons":Counter()}
        for s in p["samples"]:
            rows = []
            reasons = Counter()
            pressure = gm.pressure_hpa_at(s["z_m"]+2)
            for pts in columns.get(s["cell"],[None]*len(times)):
                values,reason = interpolate(pts,s["z_m"]+2)
                if values is None:
                    rows.append(None)
                else:
                    t,td = values
                    tw = gm.wet_bulb_psychro(t,td,pressure)
                    if finite(tw):
                        rows.append([round(t,3),round(td,3),round(tw,3)])
                        coverage[model]["valid"] += 1
                    else:
                        rows.append(None)
                        reason="invalid_tw"
                reasons[reason]+=1
            coverage[model]["reasons"].update(reasons)
            result.append({"sample":s["id"],"model":model,"values":rows,
                           "known_hours":sum(v is not None for v in rows),
                           "hours_tw_le_minus2":sum(v is not None and v[2]<=-2 for v in rows),
                           "hours_tw_le_minus4":sum(v is not None and v[2]<=-4 for v in rows),
                           "reasons":dict(reasons)})
    return {"kind":weather["kind"],"times":times,"model_cycle":weather.get("model_cycle","UNVERIFIED"),
            "columns":["temperature_c","dewpoint_c","wetbulb_c"],"coverage":coverage,"rows":result,
            "operational":False,"production_m3":None,"opening_probability":None,
            "limitations":["Three sampled vertices per way, not complete piste weather",
                           "No extrapolation, no calibrated terrain correction, no independent model at each sample",
                           "Threshold-hour counts are lower bounds if hours missing; no production inference"]}


def synthetic(p):
    times=[(datetime(2026,12,18,tzinfo=timezone.utc)+timedelta(hours=i)).isoformat() for i in range(48)]
    h={"time":times,"temperature_2m":[-3.]*48,"dew_point_2m":[-5.]*48}
    for level,z,t in zip(gm.NIVELES,(1600.,2000.,2500.,3100.),(-4.,-5.,-7.,-10.)):
        h[f"geopotential_height_{level}hPa"]=[z]*48
        h[f"temperature_{level}hPa"]=[t]*48
        h[f"relative_humidity_{level}hPa"]=[80.]*48
    return {"kind":"SYNTHETIC","model_cycle":"FICTIONAL","times":times,
            "models":{"fixture":{k:{"elevation":1500.,"hourly":h} for k in p["cells"]}}}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for n in ("graph","profiles","out"):
        a.add_argument("--"+n,type=Path,required=True)
    a.add_argument("--relief-dir",type=Path,default=RELIEF)
    m=a.add_mutually_exclusive_group(required=True)
    m.add_argument("--prepare",action="store_true")
    m.add_argument("--synthetic",action="store_true")
    m.add_argument("--weather",type=Path)
    args=a.parse_args()
    raw=args.graph.read_bytes()
    graph=json.loads(raw)
    pr=args.profiles.read_bytes()
    profiles=json.loads(pr)
    if profiles.get("source_sha256")!=hashlib.sha256(raw).hexdigest() or not graph.get("dem_sha256") or profiles.get("dem_sha256")!=graph["dem_sha256"]:
        raise ValueError("Graph/profile provenance mismatch")
    assets=[v for v in gm.leer_activos(args.relief_dir) if v["estacion"]=="grandvalira"]
    if len(assets)!=573 or len(profiles["profiles"])!=514:
        raise ValueError("Unexpected frozen inventory")
    p=plan(assets,graph,profiles)
    p["source_sha256"]={"graph":hashlib.sha256(raw).hexdigest(),"profiles":hashlib.sha256(pr).hexdigest(),
                       "cannons":hashlib.sha256((args.relief_dir/"grandvalira-canones-relieve.csv").read_bytes()).hexdigest()}
    if args.prepare:
        report=p
    else:
        weather_raw=args.weather.read_bytes() if args.weather else None
        w=json.loads(weather_raw) if weather_raw else synthetic(p)
        report=diagnose(p,w)
        report["plan"]=p
        report["weather_sha256"]=hashlib.sha256(weather_raw).hexdigest() if weather_raw else None
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({"samples":len(p["samples"]),"cells":len(p["cells"]),
                      "coverage":report.get("coverage"),"kind":report.get("kind","PLAN")}))


if __name__=="__main__":
    main()
