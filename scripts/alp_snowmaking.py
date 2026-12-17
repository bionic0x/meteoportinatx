#!/usr/bin/env python3
"""ALP-04: scenario water and retained mass by candidate OSM piste; no actual production."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from geo05_simulador import SUPUESTOS, MOTIVOS, f_produccion, conservacion


def known(x):
    return type(x) in (float, int) and math.isfinite(x)


def hourly_times(values):
    times = [datetime.fromisoformat(x) for x in values]
    if not times or any(b-a != timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("contiguous hourly UTC series required")
    return times


def asset_series(a,p,n):
    tw,v = a["tw_central"],a["viento_ms"]
    if len(tw)!=n or len(v)!=n:
        raise ValueError("unaligned asset series")
    return [None if not known(t) or not known(w) or w<0 else
            (0.0 if w>p["v_paro_ms"] else f_produccion(t,p,p["agua_C"])*p["q_nom_ls"]*3.6)
            for t,w in zip(tw,v)]


def first_layer(a,q,times,p):
    """First complete positive run only, per gun; no bridging unknown hours."""
    start = next((i for i,v in enumerate(q) if v is not None and v>0),None)
    if start is None or any(v is None for v in q[:start]):
        return None
    end = start
    while end<len(q) and q[end] is not None and q[end]>0:
        end += 1
    if end==len(q) or q[end] is None:
        return None
    water = sum(q[start:end])
    mass = water*1000*p["eta"]
    area = p["area_influencia_m2"]
    swe = mass/area
    meteo=[]
    for i in range(end,min(end+72,len(q))):
        vals = [a[k][i] for k in ("t_central","tw_central","viento_ms","precip_mm")]
        if not all(known(x) for x in vals) or vals[2]<0 or vals[3]<0:
            break
        meteo.append(dict(zip(("t","tw","v","pr"),vals),iso=times[i]))
    rad=a.get("rad21dic")
    if not known(rad) or rad<0:
        return {"initial_mass_kg":mass,"start":times[start],"end_exclusive":times[end],
                "retained_kg":{str(h):None for h in (24,48,72)}}
    c=conservacion(swe,p["rho_prod"],meteo,rad,p)
    return {"initial_mass_kg":mass,"start":times[start],"end_exclusive":times[end],
            "retained_kg":{str(h):min(mass,c[h][0]*area) if c[h] is not None else None
                           for h in (24,48,72)}}


def simulate(data, associations, terrain):
    times=data["tiempos"]
    hourly_times(times)
    n=len(times)
    if terrain.get("schema")!="alp-terrain/1":
        raise ValueError("invalid terrain schema")
    pistes={r["osm_id"]:r for r in terrain["profiles"] if r["kind"]=="piste"}
    groups=defaultdict(list)
    seen=set()
    for a in data["activos"]:
        if a["estacion"]!="masella":
            continue
        oid=a["id"]
        if oid in seen:
            raise ValueError("duplicate gun")
        seen.add(oid)
        assoc=associations.get(oid,{})
        candidate=assoc.get("pista_candidatas","")
        if (assoc.get("pista_estado")=="asociada_controlada" and candidate in pistes):
            groups[candidate].append(a)
        else:
            groups["UNALLOCATED"].append(a)
    out={"schema":"alp-snowmaking/1","scope":"mapped_osm_sample_only",
         "forecast_issued_at":data["emitido_utc"],"hours":n,"sample_guns":len(seen),
         "candidate_pistes":sum(k!="UNALLOCATED" for k in groups),
         "unallocated_guns":len(groups.get("UNALLOCATED",[])),
         "la_molina":{"state":"UNKNOWN","reason":"no mapped guns in GEO-05"},
         "hydraulic_capacity_m3h":None,"actual_production":None,"scenarios":{},
         "assumptions":SUPUESTOS,"assumption_reasons":MOTIVOS,
         "warning":"Machine-limited scenarios only; no verified hydraulic cap or piste area; no fleet scaling."}
    for name,p in SUPUESTOS.items():
        rows=[]
        for oid,assets in sorted(groups.items()):
            series=[asset_series(a,p,n) for a in assets]
            missing=sum(x is None for q in series for x in q)
            water=sum(x for q in series for x in q if x is not None)
            layers=[first_layer(a,q,times,p) for a,q in zip(assets,series)]
            t=pistes.get(oid,{})
            rows.append({"piste_osm_id":None if oid=="UNALLOCATED" else oid,
                         "association":"unallocated" if oid=="UNALLOCATED" else "controlled_candidate_unverified",
                         "guns":len(assets),"missing_gun_hours":missing,
                         "known_hours_water_m3":round(water,3),
                         "full_horizon_water_m3":None if missing else round(water,3),
                         "known_hours_snow_mass_kg":round(water*1000*p["eta"],3),
                         "terrain_min_m":t.get("min_sampled_m"),"terrain_max_m":t.get("max_sampled_m"),
                         "terrain_median_slope_deg":t.get("median_sampled_slope_deg"),
                         "terrain_coverage":t.get("elevation_coverage"),
                         "first_complete_layers":[{"gun_id":a["id"],**layer}
                                                  for a,layer in zip(assets,layers) if layer is not None],
                         "piste_depth_cm":None,"actual_open_state":None})
        out["scenarios"][name]=rows
    return out


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    root=Path(__file__).resolve().parents[1]
    parser.add_argument("--meteo",type=Path,default=root/"lab/v07/datos/innivacion.json")
    parser.add_argument("--associations",type=Path,default=root/"docs/datos/innivacion/osm/masella-canones.csv")
    parser.add_argument("--terrain",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args(argv)
    sources={k:getattr(args,k).read_bytes() for k in ("meteo","associations","terrain")}
    rows=list(csv.DictReader(sources["associations"].decode("utf-8").splitlines()))
    associations={r["osm_id"]:r for r in rows}
    if len(associations)!=len(rows):
        raise ValueError("duplicate association")
    out=simulate(json.loads(sources["meteo"]),associations,json.loads(sources["terrain"]))
    out["source_sha256"]={k:hashlib.sha256(v).hexdigest() for k,v in sources.items()}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:out[k] for k in ("forecast_issued_at","sample_guns","candidate_pistes","unallocated_guns")}))
    for name,rows in out["scenarios"].items():
        print(json.dumps({"scenario":name,"known_hours_water_m3":round(sum(r["known_hours_water_m3"] for r in rows),2),
                          "missing_gun_hours":sum(r["missing_gun_hours"] for r in rows),
                          "complete_layers":sum(len(r["first_complete_layers"]) for r in rows)}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
