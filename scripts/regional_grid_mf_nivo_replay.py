#!/usr/bin/env python3
"""Replay French nivo archive with WIGOS identity and explicit measurement scope."""
import argparse
from collections import Counter,defaultdict
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import regional_grid_mf_nivo as capture

ROOT=Path(__file__).resolve().parents[1]
DOC="https://donneespubliques.meteofrance.fr/client/document/doc_parametres_nivo_197.pdf"
FIELDS={"ht_neige":("m","depth_cm",100.,0.,20.),"ssfrai":("m","fresh_depth_cm",100.,0.,5.),
        "neige_fraiche":("m","fresh_depth_alt_cm",100.,0.,5.),
        "m_vol_neige":("kg/m3","sample_density_kg_m3",1.,1.,1000.),
        "teneur_eau":("%","sample_liquid_volume_pct",1.,0.,100.),
        "t_neige":("K","surface_snow_temperature_k",1.,180.,278.),
        "ff":("m/s","wind_ms",1.,0.,150.)}

def sha(b):return hashlib.sha256(b).hexdigest()

def num(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None

def stamp(v):
    d=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
    if d.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    return d

def dist(a,b):
    return 111.2*math.hypot(a[0]-b[0],(a[1]-b[1])*math.cos(math.radians((a[0]+b[0])/2)))

def inventory():
    raw=(ROOT/"docs/datos/sepi-ops/estaciones_nieve.csv").read_bytes()
    rows={}
    for r in csv.DictReader(raw.decode("utf-8-sig").splitlines()):
        if r["fuente"]=="Météo-France" and r["id"].isdigit():
            loc=[float(r[k]) for k in ("lat","lon","alt_m")]
            if r["id"] in rows and loc!=rows[r["id"]]["location"]:raise ValueError("ambiguous inventory")
            rows[r["id"]]={"name":r["nombre"],"location":loc}
    return rows,sha(raw)

def normalize(r,cutoff):
    obs=stamp(r["validity_time"]);insert=stamp(r["insert_time"])
    if not obs<=insert<=cutoff:raise ValueError("invalid availability")
    loc=[num(r[k]) for k in ("lat","lon","Altitude")]
    if None in loc or not -90<=loc[0]<=90 or not -180<=loc[1]<=180:raise ValueError("invalid location")
    values={}
    for k,(_,target,scale,low,high) in FIELDS.items():
        v=num(r.get(k))
        values[target]=round(v*scale,5) if v is not None and low<=v<=high else None
    return {"wigos":r["geo_id_wigos"],"wmo":r["geo_id_wmo"],"name":r["name"],"location":loc,
            "observed_at":obs.isoformat(),"inserted_at":insert.isoformat(),
            "qc":"SOURCE_QC_UNSPECIFIED","values":values,
            "homogeneity_raw":r.get("homogeneite"),"fresh_period_raw":r.get("perssfrai"),
            "drift_code_raw":r.get("chasse_neige"),"raw_row_sha256":sha(json.dumps(r,sort_keys=True,ensure_ascii=False).encode()),
            "whole_pack_swe_mm":None,"initialization_state":"UNKNOWN"}

def replay(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m.get("schema")!="regional-mf-nivo-capture/1" or m["state"]!="CAPTURED":raise ValueError("invalid source")
    raw=(src/"nivo_2026.csv.gz").read_bytes()
    if sha(raw)!=m["source_sha256"]:raise ValueError("archive digest mismatch")
    if sha((src/"dataset.json").read_bytes())!=m["metadata_sha256"]:raise ValueError("metadata digest mismatch")
    cutoff=stamp(m["retrieved_utc"]);inv,inv_hash=inventory()
    reader=csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)),encoding="utf-8-sig"),delimiter=";")
    required={"geo_id_wigos","geo_id_wmo","name","lat","lon","Altitude","insert_time","validity_time",*FIELDS}
    if not required.issubset(reader.fieldnames or []):raise ValueError("unexpected schema")
    groups=defaultdict(list);bad=Counter();total=0
    for r in reader:
        total+=1
        lat,lon=num(r["lat"]),num(r["lon"])
        if lat is None or lon is None or not 42<=lat<=43.3 or not .8<=lon<=2.8:continue
        try:row=normalize(r,cutoff)
        except (ValueError,TypeError,KeyError):bad["INVALID_ROW"]+=1;continue
        if not row["wigos"]:bad["MISSING_WIGOS"]+=1;continue
        groups[row["wigos"]].append(row)
    report={"schema":"regional-mf-nivo-replay/1","source_manifest_sha256":sha(mr),
            "source_sha256":sha(raw),"inventory_sha256":inv_hash,"documentation":DOC,
            "captured_at":m["retrieved_utc"],"source_rows":total,"rejections":dict(bad),"stations":{},
            "actual_initial_pack":None,"calibrated":False,
            "note":"WIGOS local identifier suffix is a candidate crosswalk only; require matching coordinates and elevation. Values range-screened, not source-QC-certified. Sample density and liquid content do not establish whole-pack mass. Insert time is not proof of first public availability."}
    for wid,rows in sorted(groups.items()):
        locs={tuple(r["location"]) for r in rows}
        loc=list(next(iter(locs))) if len(locs)==1 else None
        suffix=wid.split("-")[-1]
        suffix=suffix.zfill(8) if suffix.isdigit() and len(suffix)<=8 else suffix
        cand=inv.get(suffix)
        match=bool(cand and loc and dist(loc,cand["location"])<=1. and abs(loc[2]-cand["location"][2])<=100.)
        counts=Counter(r["observed_at"] for r in rows)
        unique=sorted([r for r in rows if counts[r["observed_at"]]==1],key=lambda r:r["observed_at"])
        field_counts={k:sum(r["values"][k] is not None for r in unique) for _,k,*_ in FIELDS.values()}
        latest={k:next(({"time":r["observed_at"],"inserted_at":r["inserted_at"],"value":r["values"][k]} for r in reversed(unique) if r["values"][k] is not None),None) for k in field_counts}
        december=[r for r in unique if r["observed_at"]>="2026-12-01"]
        report["stations"][wid]={"names":sorted({r["name"] for r in rows}),"location":loc,
            "wmo_ids":sorted({r["wmo"] for r in rows}),"inventory_candidate":suffix if cand else None,
            "crosswalk":"GEOGRAPHIC_MATCH_CANDIDATE" if match else "UNRESOLVED",
            "rows":len(rows),"duplicate_rows_excluded":len(rows)-len(unique),"valid_range_counts":field_counts,
            "december_rows":len(december),"latest":latest,
            "paired_depth_density_count":sum(r["values"]["depth_cm"] is not None and r["values"]["sample_density_kg_m3"] is not None for r in unique),
            "paired_depth_density_liquid_count":sum(all(r["values"][k] is not None for k in ("depth_cm","sample_density_kg_m3","sample_liquid_volume_pct")) for r in unique),
            "records":unique}
    out.mkdir(parents=True,exist_ok=True)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    compact={**report,"stations":{k:{a:b for a,b in v.items() if a!="records"} for k,v in report["stations"].items()}}
    print(json.dumps(compact,ensure_ascii=False,allow_nan=False))
    return bool(report["stations"])

def selftest():
    row={"geo_id_wigos":"0-250-0-66124402","geo_id_wmo":"123","name":"TEST","lat":"42.535167","lon":"2.021","Altitude":"2144",
         "validity_time":"2026-12-19T06:00:00Z","insert_time":"2026-12-19T07:00:00Z","ht_neige":".42","m_vol_neige":"250","teneur_eau":"-99"}
    r=normalize(row,stamp("2026-12-19T08:00:00Z"))
    assert r["values"]["depth_cm"]==42 and r["values"]["sample_density_kg_m3"]==250
    assert r["values"]["sample_liquid_volume_pct"] is None and r["whole_pack_swe_mm"] is None
    try:normalize(row,stamp("2026-12-19T06:30:00Z"))
    except ValueError:pass
    else:raise AssertionError("future insertion accepted")
    print("French WIGOS replay selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("mf"))
    p.add_argument("--out",type=Path,default=Path("regional-mf-nivo-replay"))
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest:selftest()
    else:raise SystemExit(0 if replay(a.source,a.out) else 2)
