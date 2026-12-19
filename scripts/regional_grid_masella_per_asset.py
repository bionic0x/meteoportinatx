#!/usr/bin/env python3
"""Per-asset nearest native-grid acquisition at Masella, strict spatial and lineage gates."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import time
from urllib.parse import urlencode
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot
import regional_grid_sx_angular as angular
import regional_grid_deterministic_phase as det
import regional_grid_terrain_solar as terrain
import regional_grid_sma_spatial as spatial
import regional_grid_5d as grid
import geo05_microclima as geo

BATCH=10
UTC=dt.timezone.utc

def digest(obj):
    return pilot.sha(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode())

def unpack(raw,n):
    rows=json.loads(raw)
    if n==1 and isinstance(rows,dict):rows=[rows]
    if not isinstance(rows,list) or len(rows)!=n or not all(isinstance(r,dict) for r in rows):
        raise ValueError("provider response count/order contract")
    return rows

def native(row):
    loc=tuple(row.get(k) for k in ("latitude","longitude","elevation"))
    if not all(grid.finite(v) for v in loc) or not -90<=loc[0]<=90 or not -180<=loc[1]<=180:
        raise ValueError("invalid native location")
    return loc

def canonical(row,model):
    r,levels=base.normalize(row,model)
    return r,levels,digest(r)

def collect(model,assets,out):
    receipts=[];candidates={};groups=defaultdict(set)
    for begin in range(0,len(assets),BATCH):
        batch=assets[begin:begin+BATCH]
        ids=[a["id"] for a in batch]
        q=urlencode({"latitude":",".join(str(a["lat"]) for a in batch),
                     "longitude":",".join(str(a["lon"]) for a in batch),
                     "elevation":",".join("nan" for a in batch),"cell_selection":"nearest","models":model,
                     "hourly":",".join({**det.FIELDS,**pilot.WIND}),"timezone":"GMT","forecast_days":3,"wind_speed_unit":"kmh"})
        url="https://api.open-meteo.com/v1/forecast?"+q
        rec={"requested_at":dt.datetime.now(UTC).isoformat(),"model":model,"requested_ids":ids,
             "requested_coordinates":[[a["lat"],a["lon"]] for a in batch],"url":url,"state":"UNKNOWN"}
        receipts.append(rec)
        try:
            raw=grid.read_with_retry(url,rec)
            if len(raw)>20_000_000:raise ValueError("oversized")
            f=out/f"{model}-{begin:03}.json";f.write_bytes(raw)
            rec.update(file=f.name,sha256=pilot.sha(raw))
            rows=unpack(raw,len(batch))
            for idx,(a,row) in enumerate(zip(batch,rows)):
                c={"receipt_file":f.name,"response_index":idx,"state":"UNKNOWN"}
                candidates[a["id"]]=c
                try:
                    loc=native(row)
                    c["location"]=loc
                    c["distance_km"]=spatial.distance(loc,(a["lat"],a["lon"]))
                    # Response order is provider's positional contract; enforce spatial plausibility.
                    if c["distance_km"]>pilot.LIMIT_KM:raise ValueError("returned node too distant")
                    norm,levels,h=canonical(row,model)
                    c.update(state="RECEIVED",row=norm,levels=levels,hourly_sha256=h)
                    groups[loc].add(h)
                except Exception as exc:c["error"]=str(exc)
            rec["state"]="OK" if all(candidates[i]["state"]=="RECEIVED" for i in ids) else "PARTIAL"
        except Exception as exc:rec["error"]=str(exc)
        rec["retrieved_at"]=dt.datetime.now(UTC).isoformat()
        time.sleep(1)
    return receipts,candidates,groups

def evaluate(model,assets,profiles,dem,start,end,out):
    receipts,candidates,groups=collect(model,assets,out)
    results={}
    conflicts={loc for loc,hashes in groups.items() if len(hashes)!=1}
    for a in assets:
        c=candidates.get(a["id"])
        r={"asset_location":[a["lat"],a["lon"],a["z"]],"piste_link":a["pista_estado"],
           "machine_model":a["modelo_maquina"],"state":"UNKNOWN_RESPONSE"}
        results[a["id"]]=r
        if not c:continue
        r.update({k:v for k,v in c.items() if k not in ("row","levels","state")})
        if c["state"]!="RECEIVED":continue
        if c["location"] in conflicts:
            r["state"]="CONFLICTING_NATIVE_SERIES";continue
        r.update(base.screen(a,c["location"],dem))
        if r["blockers"]:
            r["state"]="GEOMETRIC_REJECTED";continue
        try:
            r.update(base.diagnose(c["row"],c["levels"],a,start,end,profiles[a["id"]]))
            r["state"]="DIAGNOSTIC"
        except Exception as exc:r["error"]=str(exc)
    counts=Counter(r["state"] for r in results.values())
    d=[r for r in results.values() if r["state"]=="DIAGNOSTIC"]
    return {"receipts":receipts,"assets":results,"counts":dict(counts),
            "unique_native_locations":len(groups),"unique_normalized_series":len(set().union(*groups.values())) if groups else 0,
            "conflicting_locations":[list(n) for n in sorted(conflicts)],
            "complete_assets":sum(r["windows"]["both"]["unknown"]==0 for r in d),
            "node_multiplicity":dict(Counter(str(r["location"]) for r in results.values() if r.get("hourly_sha256"))),
            "blockers":dict(Counter(b for r in results.values() for b in r.get("blockers",[])))}

def run(out):
    out.mkdir(parents=True,exist_ok=False)
    osm=grid.ROOT/"docs/datos/innivacion/osm"
    assets=sorted((a for a in geo.leer_activos(osm) if a["estacion"]=="masella" and grid.finite(a["z"])),key=lambda a:a["id"])
    if not assets or len({a["id"] for a in assets})!=len(assets):raise ValueError("inventory identity")
    start=(dt.datetime.now(UTC)+dt.timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    end=start+dt.timedelta(hours=24)
    dem=terrain.DEM(terrain.ROOT)
    profiles={a["id"]:{az:angular.sx(dem,a["lat"],a["lon"],az) for az in angular.SECTORS} for a in assets}
    report={"schema":"regional-masella-native-per-asset/1","period":[start.isoformat(),end.isoformat()],
            "inventory_sha256":pilot.sha((osm/"masella-canones-relieve.csv").read_bytes()),
            "inventory_count":len(assets),"models":{},"cycle_utc":None,"calibrated":False,"operational":False,
            "note":"Fixed per-asset coordinate requests, positional provider contract plus distance check. No alternate node substitution or below-surface extrapolation. Duplicate native locations with different normalized series are rejected. New acquisition: centroid pilot cannot be treated as same-cycle paired evidence. Deterministic hourly sensitivities, not production."}
    for model in det.MODELS:
        report["models"][model]=evaluate(model,assets,profiles,dem,start,end,out)
    report["terrain_manifest_sha256"]=pilot.sha((terrain.ROOT/"manifest.json").read_bytes())
    report["terrain_tile_sha256"]=dem.hashes
    report["sx_profiles"]=profiles
    common=[a["id"] for a in assets if all(r["assets"][a["id"]]["state"]=="DIAGNOSTIC" and r["assets"][a["id"]]["windows"]["both"]["unknown"]==0 for r in report["models"].values())]
    report["common_complete_assets"]=common
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={}
    for m,r in report["models"].items():
        d=[a for a in r["assets"].values() if a["state"]=="DIAGNOSTIC"]
        complete=[a for a in d if a["windows"]["both"]["unknown"]==0]
        compact[m]={k:v for k,v in r.items() if k not in ("receipts","assets")}
        compact[m]["receipts"]=dict(Counter(x["state"] for x in r["receipts"]))
        compact[m]["native_location_altitudes"]=sorted({a["location"][2] for a in r["assets"].values() if "location" in a})
        compact[m]["complete_both_hours_range"]=[min(a["windows"]["both"]["lower"] for a in complete),max(a["windows"]["both"]["upper"] for a in complete)] if complete else None
        compact[m]["common_both_hours_range"]=[min(r["assets"][k]["windows"]["both"]["lower"] for k in common),max(r["assets"][k]["windows"]["both"]["upper"] for k in common)] if common else None
    print(json.dumps({"schema":report["schema"],"inventory_count":len(assets),"common_complete_assets":len(common),"models":compact},ensure_ascii=False,allow_nan=False))
    return any(r["counts"].get("DIAGNOSTIC",0) for r in report["models"].values())

def selftest():
    assert unpack(b'{"latitude":42}',1)==[{"latitude":42}]
    assert unpack(b'[{"latitude":42},{"latitude":43}]',2)[1]["latitude"]==43
    try:unpack(b'[{}]',2)
    except ValueError:pass
    else:raise AssertionError("partial batch accepted")
    assert digest({"a":1,"b":2})==digest({"b":2,"a":1})
    base.selftest()
    print("Masella per-asset native selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=Path("regional-masella-per-asset"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if run(a.out) else 2)
