#!/usr/bin/env python3
"""H5: ten-day evidence summary from one verified NWP capture; no calibrated probabilities."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alp_microclimate import excluded, utc, STATIONS, read_records
from nwp_capture import _series

HOURS=240
MIN_MEMBERS=10


def finite(v):
    return type(v) in (float,int) and math.isfinite(v)


def axis_at(asof):
    first=asof.replace(minute=0,second=0,microsecond=0)+timedelta(hours=1)
    return [(first+timedelta(hours=i)).isoformat() for i in range(HOURS)]


def aligned(times,values,axis):
    if len(times)!=len(values):
        raise ValueError("series length mismatch")
    ts=[utc(t).isoformat() for t in times]
    if len(set(ts))!=len(ts) or any(utc(b)-utc(a)!=timedelta(hours=1) for a,b in zip(ts,ts[1:])):
        raise ValueError("invalid hourly axis")
    lookup=dict(zip(ts,values))
    return [v if finite(v:=lookup.get(t)) else None for t in axis]


def has_window(values,threshold,minimum=4):
    run=0
    for v in values:
        run=run+1 if v is not None and v<=threshold else 0
        if run>=minimum:
            return True
    return False


def window_start_in_block(values,threshold):
    """A four-sample run starting within a 24h block, including up to 3 following samples."""
    if len(values)!=27 or any(v is None for v in values):
        return None
    return any(all(v<=threshold for v in values[i:i+4]) for i in range(24))


def ensemble_blocks(times,tw,expected,axis):
    if not set(tw)<=set(expected):
        raise ValueError("unexpected derived member")
    members={m:aligned(times,tw.get(m,[None]*len(times)),axis) for m in expected}
    result=[]
    for i in range(0,HOURS,24):
        complete=[v[i:i+24] for v in members.values() if all(x is not None for x in v[i:i+24])]
        n=len(complete)
        cross=[v[i:i+27] for v in members.values() if len(v[i:i+27])==27 and all(x is not None for x in v[i:i+27])]
        nc=len(cross)
        result.append({"start_utc":axis[i],"expected_members":len(expected),"complete_members":n,
                       "fraction_members_with_4h_tw_le_minus2":sum(has_window(v,-2) for v in complete)/n if n>=MIN_MEMBERS else None,
                       "fraction_members_with_4h_tw_le_minus4":sum(has_window(v,-4) for v in complete)/n if n>=MIN_MEMBERS else None,
                       "complete_members_27h":nc,
                       "fraction_members_with_4h_start_le_minus2":sum(window_start_in_block(v,-2) for v in cross)/nc if nc>=MIN_MEMBERS else None,
                       "fraction_members_with_4h_start_le_minus4":sum(window_start_in_block(v,-4) for v in cross)/nc if nc>=MIN_MEMBERS else None})
    return result


def eligible(meta,asof):
    if meta.get("inicializacion_estado")!="OK" or not meta.get("inicializacion_utc") or not meta.get("descarga_utc"):
        return False
    issue,capture,download=map(utc,(meta["inicializacion_utc"],meta["captura_utc"],meta["descarga_utc"]))
    return issue<=capture<=download<=asof and asof-issue<=timedelta(hours=36) and asof-download<=timedelta(hours=12)


def records(root):
    paths=list((root/"indice").glob("*.json"))
    if len(paths)!=1:
        raise ValueError("exactly one frozen capture index required")
    raw=paths[0].read_bytes()
    index=json.loads(raw)
    for rel,h in index["ficheros"].items():
        if not rel.startswith("operacional/"):
            continue
        p=(root/rel).resolve()
        if root.resolve() not in p.parents:
            raise ValueError("unsafe archive path")
        content=p.read_bytes()
        if hashlib.sha256(content).hexdigest()!=h:
            raise ValueError("archive digest mismatch")
        rec=json.loads(gzip.decompress(content))
        if rec["pista"]!="operacional" or rec["modelo"]!=rel.split("/")[1]:
            raise ValueError("record identity mismatch")
        if rec["tipo"]=="ensemble":
            yield rec,h


def ensemble_record(rec,digest,asof,axis):
    if not eligible(rec["tiempos"],asof):
        return None
    rows=rec["original"]["json"]
    rows=rows if isinstance(rows,list) else [rows]
    points=rec["puntos"]
    if len(rows)!=len(points) or len({p["id"] for p in points})!=len(points):
        raise ValueError("ensemble point mismatch")
    result={"model":rec["modelo"],"family":rec["familia"],"cycle":rec["tiempos"]["inicializacion_utc"],
            "capture":rec["tiempos"]["captura_utc"],"downloaded_at":rec["tiempos"]["descarga_utc"],"record_sha256":digest,"points":{}}
    wanted={s+":"+l for s in STATIONS.values() for l in ("base","upper")}
    for row,p in zip(rows,points):
        if p["id"] not in wanted:
            continue
        if row.get("utc_offset_seconds")!=0:
            raise ValueError("non-UTC ensemble")
        h=row["hourly"]
        expected={str(k) for k in _series(h,"temperature_2m",rec["modelo"])}
        tw=rec["derivados"]["tw_c"].get(p["id"],{})
        # Archived derived Tw retains its original pressure-method provenance.
        result["points"][p["id"]]={"requested_elevation_m":p["cota_pedida_m"],
            "returned_elevation_m":p["cota_proveedor_m"],"tw_methods":rec["derivados"]["tw_fuentes"],
            "blocks":ensemble_blocks(h["time"],tw,expected,axis)}
    return result


def verify_profile_receipts(micro,archive,asof):
    """Bind derived model identity to the exact indexed NWP receipt and its download time."""
    receipts={h:rec for rec,h in read_records(archive)}
    out=[]
    for m in micro["models"]:
        rec=receipts.get(m["record_sha256"])
        if rec is None or rec["modelo"]!=m["model"]:
            raise ValueError("unmatched profile receipt")
        meta=rec["tiempos"]
        if (utc(meta["inicializacion_utc"])!=utc(m["cycle"])
                or utc(meta["captura_utc"])!=utc(m["captured_at"])):
            raise ValueError("profile receipt time mismatch")
        if eligible(meta,asof):
            out.append({**m,"downloaded_at":meta["descarga_utc"]})
    return {**micro,"models":out}


def profile_summary(micro,axis,asof):
    if micro.get("schema")!="alp-microclimate/1":
        raise ValueError("invalid profile summary")
    out=[]
    for m in micro["models"]:
        issue,capture=utc(m["cycle"]),utc(m["captured_at"])
        if not issue<=capture<=asof or asof-issue>timedelta(hours=36) or asof-capture>timedelta(hours=12):
            continue
        stations={}
        vertical_quality={}
        for d,s in m["stations"].items():
            vertical_quality[d]=s.get("quality",{"status":"UNKNOWN_LEGACY_CAPTURE"})
            pistes=[]
            for w in s["pistes"]:
                vals=aligned(s["times_utc"],w["worst_sampled_band_tw_c"],axis)
                blocks=[]
                for i in range(0,HOURS,24):
                    v=vals[i:i+24]
                    known=[x for x in v if x is not None]
                    blocks.append({"start_utc":axis[i],"known_hours":len(known),
                                   "tw_min_c":min(known) if len(known)==24 else None,
                                   "window_le_minus2":has_window(v,-2) if len(known)==24 else None,
                                   "window_le_minus4":has_window(v,-4) if len(known)==24 else None,
                                   "window_start_le_minus2":window_start_in_block(vals[i:i+27],-2),
                                   "window_start_le_minus4":window_start_in_block(vals[i:i+27],-4)})
                pistes.append({"osm_id":w["osm_id"],"name":w["name"],"blocks":blocks})
            stations[d]=pistes
        out.append({"model":m["model"],"cycle":m["cycle"],"capture":m["captured_at"],
                    "record_sha256":m["record_sha256"],"downloaded_at":m.get("downloaded_at"),
                    "stations":stations,"vertical_quality":vertical_quality})
    return out


def excluded_models(micro,profiles):
    """Models rejected upstream plus those whose cycle or capture is too old for this forecast."""
    kept={m["model"] for m in profiles}
    aged=[excluded(m["model"],m["cycle"],{"status":"STALE","reason":"TOO_OLD_AT_FORECAST_TIME"})
          for m in micro["models"] if m["model"] not in kept]
    return [*micro.get("excluded_models",[]),*aged]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--microclimate",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    asof=datetime.now(timezone.utc)
    axis=axis_at(asof)
    raw=a.microclimate.read_bytes()
    source=json.loads(raw)
    micro=verify_profile_receipts(source,a.archive,asof)
    profiles=profile_summary(micro,axis,asof)
    ensembles=[x for rec,h in records(a.archive) if (x:=ensemble_record(rec,h,asof,axis)) is not None]
    result={"schema":"alp-forecast/1","generated_at":asof.isoformat(),"first_hour_utc":axis[0],
            "last_hour_utc":axis[-1],"hours":HOURS,"blocks":"24-hour UTC blocks from next full hour",
            "source_sha256":{"microclimate":hashlib.sha256(raw).hexdigest()},
            "profiles":profiles,"excluded_profile_models":excluded_models(source,profiles),
            "ensembles":ensembles,"minimum_complete_members":MIN_MEMBERS,
            "cross_block_window":"four qualifying hourly samples starting in the block; requires 27 known hours; last block unknown",
            "calibrated":False,"actual_production":None,"opening_probability":None,
            "warning":"Ensemble fractions per model at requested base/upper points; not piste probabilities. No pooled weights, no current observed conditions."}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"first_hour_utc":axis[0],"last_hour_utc":axis[-1],
         "profile_models":[{"model":m["model"],"cycle":m["cycle"],
            "complete_piste_blocks":{d:sum(b["known_hours"]==24 for w in ws for b in w["blocks"]) for d,ws in m["stations"].items()}} for m in profiles],
         "ensemble_models":[{"model":m["model"],"cycle":m["cycle"],
             "complete_supported_blocks":{d:sum(b["complete_members"]>=MIN_MEMBERS for b in v["blocks"]) for d,v in m["points"].items()}} for m in ensembles]}))
    return 0 if profiles or ensembles else 1


if __name__=="__main__":
    raise SystemExit(main())
