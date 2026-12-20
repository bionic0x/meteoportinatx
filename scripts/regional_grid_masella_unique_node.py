#!/usr/bin/env python3
"""Fresh single-response native-node acquisition using an immutable mapping; no cycle claim."""
import argparse
from collections import Counter
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlencode
import regional_grid_masella_per_asset as per
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot
import regional_grid_deterministic_phase as det
import regional_grid_terrain_solar as terrain
import regional_grid_5d as grid
import geo05_microclima as geo

UTC=dt.timezone.utc

def mapping(src,m,model,assets):
    r=m["models"][model]
    rows={};seen=set()
    for rec in r["receipts"]:
        if not rec.get("file"):continue
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("unsafe filename")
        raw=(src/rec["file"]).read_bytes()
        if pilot.sha(raw)!=rec["sha256"]:raise ValueError("receipt digest")
        for i,(aid,row) in enumerate(zip(rec["requested_ids"],per.unpack(raw,len(rec["requested_ids"])))):
            if aid in seen or aid not in assets:raise ValueError("asset identity")
            seen.add(aid);saved=r["assets"][aid]
            a=assets[aid]
            if rec["requested_coordinates"][i]!=[a["lat"],a["lon"]]:raise ValueError("request coordinates")
            if not saved.get("hourly_sha256"):continue
            loc=per.native(row);_,_,h=per.canonical(row,model)
            if list(loc)!=saved["location"] or h!=saved["hourly_sha256"] or saved["receipt_file"]!=rec["file"] or saved["response_index"]!=i:
                raise ValueError("mapping lineage")
            if per.spatial.distance(loc,(a["lat"],a["lon"]))>pilot.LIMIT_KM:raise ValueError("mapping distance")
            rows[aid]=loc
    return rows

def match(expected,payload):
    # Reject unexpected location, elevation, duplicates or missing rows. No fallback.
    by={}
    for row in payload:
        loc=per.native(row)
        if loc not in expected or loc in by:raise ValueError("native node identity changed or duplicated")
        by[loc]=row
    if set(by)!=set(expected):raise ValueError("incomplete unique node response")
    return by

def capture(model,locations,out,report):
    q=urlencode({"latitude":",".join(str(n[0]) for n in locations),
                 "longitude":",".join(str(n[1]) for n in locations),
                 "elevation":",".join("nan" for _ in locations),"cell_selection":"nearest","models":model,
                 "hourly":",".join({**det.FIELDS,**pilot.WIND}),"timezone":"GMT","forecast_days":3,"wind_speed_unit":"kmh"})
    url="https://api.open-meteo.com/v1/forecast?"+q
    report.update(url=url,requested_nodes=locations,requested_at=dt.datetime.now(UTC).isoformat())
    try:
        raw=grid.read_with_retry(url,report)
        if len(raw)>20_000_000:raise ValueError("oversized")
        f=out/(model+".json");f.write_bytes(raw)
        report.update(file=f.name,sha256=pilot.sha(raw))
        return match(locations,per.unpack(raw,len(locations)))
    finally:report["retrieved_at"]=dt.datetime.now(UTC).isoformat()

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-masella-native-per-asset/1":raise ValueError("source schema")
    osm=grid.ROOT/"docs/datos/innivacion/osm"
    if pilot.sha((osm/"masella-canones-relieve.csv").read_bytes())!=m["inventory_sha256"]:raise ValueError("inventory digest")
    if pilot.sha((terrain.ROOT/"manifest.json").read_bytes())!=m["terrain_manifest_sha256"]:raise ValueError("terrain digest")
    for f,h in m["terrain_tile_sha256"].items():
        if pilot.sha((terrain.ROOT/f).read_bytes())!=h:raise ValueError("tile digest")
    assets={a["id"]:a for a in geo.leer_activos(osm) if a["estacion"]=="masella" and grid.finite(a["z"])}
    if len(assets)!=m["inventory_count"]:raise ValueError("inventory count")
    start,end=map(dt.datetime.fromisoformat,m["period"])
    now=dt.datetime.now(UTC)
    if start<=now or end-start!=dt.timedelta(hours=24):raise ValueError("fresh capture must precede original target period")
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"regional-masella-unique-node/1","source_manifest_sha256":pilot.sha(mr),"period":m["period"],
            "models":{},"cycle_utc":None,"calibrated":False,"operational":False,
            "note":"Fresh acquisition, not repair/readmission of original conflicts. Old archive supplies only verified asset-to-node mapping. One HTTP response per family for all distinct nodes; no claim of provider-internal atomicity or initialization identity. Same response reused for all assets mapped to each exact node. No cross-model cycle matching."}
    dem=terrain.DEM(terrain.ROOT)
    for model in det.MODELS:
        r={"state":"UNKNOWN","assets":{}}
        report["models"][model]=r
        try:
            mp=mapping(src,m,model,assets)
            nodes=sorted(set(mp.values()))
            if not nodes:raise ValueError("empty mapping")
            raw= capture(model,nodes,out,r)
            if dt.datetime.now(UTC)>=start:raise ValueError("capture deadline passed")
            norm={n:per.canonical(p,model) for n,p in raw.items()}
            r["node_hashes"]=[{"location":n,"normalized_sha256":v[2]} for n,v in norm.items()]
            for aid,a in assets.items():
                v={"state":"UNKNOWN_MAPPING"}
                r["assets"][aid]=v
                if aid not in mp:continue
                n=mp[aid];row,levels,h=norm[n]
                v.update(location=n,hourly_sha256=h,**base.screen(a,n,dem))
                if v["blockers"]:v["state"]="GEOMETRIC_REJECTED";continue
                profile={float(az):x for az,x in m["sx_profiles"][aid].items()}
                try:v.update(base.diagnose(row,levels,a,start,end,profile),state="DIAGNOSTIC")
                except Exception as exc:v["error"]=str(exc)
            r["state"]="DIAGNOSTIC" if any(v["state"]=="DIAGNOSTIC" for v in r["assets"].values()) else "NO_ELIGIBLE_ASSETS"
        except Exception as exc:r["error"]=str(exc)
    common=sorted(aid for aid in assets if all(r["state"]=="DIAGNOSTIC" and r["assets"].get(aid,{}).get("state")=="DIAGNOSTIC" and r["assets"][aid]["windows"]["both"]["unknown"]==0 for r in report["models"].values()))
    report["common_complete_assets"]=common
    report["terrain_tile_sha256"]=dem.hashes
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={}
    for model,r in report["models"].items():
        compact[model]={"state":r["state"],"error":r.get("error"),"nodes":r.get("node_hashes"),
                        "counts":dict(Counter(v["state"] for v in r["assets"].values())),
                        "common_both_hours_range":[min(r["assets"][k]["windows"]["both"]["lower"] for k in common),max(r["assets"][k]["windows"]["both"]["upper"] for k in common)] if common else None}
    print(json.dumps({"schema":report["schema"],"common_complete_assets":len(common),"models":compact},ensure_ascii=False,allow_nan=False))
    return any(r["state"]=="DIAGNOSTIC" for r in report["models"].values())

def selftest():
    n=(42.,2.,1700.)
    row={"latitude":42.,"longitude":2.,"elevation":1700.}
    assert match([n],[row])=={n:row}
    for bad in ([row,row],[],[{**row,"elevation":1701.}]):
        try:match([n],bad)
        except ValueError:pass
        else:raise AssertionError("invalid native response admitted")
    print("Unique native node acquisition selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("per-asset"))
    p.add_argument("--out",type=Path,default=Path("regional-masella-unique-node"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if run(a.source,a.out) else 2)
