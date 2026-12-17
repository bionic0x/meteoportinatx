#!/usr/bin/env python3
"""H8: align archived vertical meteorology to a 240-hour display axis."""
import argparse
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def stamp(s):
    t=datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset()!=timedelta(0):
        raise ValueError("UTC required")
    return t


def finite(v):
    return type(v) in (float,int) and math.isfinite(v)


def align(raw):
    mesh,micro,forecast,topo=(json.loads(raw[k]) for k in ("mesh","micro","forecast","topology"))
    if (mesh.get("schema")!="alp-mesh/1" or micro.get("schema")!="alp-microclimate/1"
            or forecast.get("schema")!="alp-forecast/1" or topo.get("schema")!="alp-topology-candidates/1"
            or forecast["source_sha256"]["microclimate"]!=digest(raw["micro"])
            or micro["source_sha256"]["terrain"]!=mesh["source_sha256"]["terrain"]
            or micro["source_sha256"]["topology"]!=digest(raw["topology"])
            or forecast.get("calibrated") is not False):
        raise ValueError("inconsistent dynamic lineage")
    if forecast["hours"]!=240:
        raise ValueError("240-hour horizon required")
    first=stamp(forecast["first_hour_utc"])
    axis=[(first+timedelta(hours=i)).isoformat() for i in range(240)]
    if stamp(axis[-1])!=stamp(forecast["last_hour_utc"]):
        raise ValueError("inconsistent forecast axis")
    domain={}
    for w in topo["ways"]:
        if w["osm_id"] in domain or len(w["domains"])!=1:
            raise ValueError("ambiguous piste")
        domain[w["osm_id"]]=w["domains"][0]
    ids=[p["id"] for p in mesh["paths"] if p["kind"]=="piste"]
    if len(ids)!=len(set(ids)) or set(ids)!=set(domain):
        raise ValueError("incomplete piste join")
    models=[]
    for f in forecast["profiles"]:
        matches=[m for m in micro["models"] if (m["model"],m["cycle"],m["record_sha256"])==
                 (f["model"],f["cycle"],f["record_sha256"])]
        if len(matches)!=1:
            raise ValueError("model identity mismatch")
        m=matches[0]
        stations={}
        for d,s in m["stations"].items():
            times=[stamp(t).isoformat() for t in s["times_utc"]]
            if len(set(times))!=len(times) or any(stamp(b)-stamp(a)!=timedelta(hours=1) for a,b in zip(times,times[1:])):
                raise ValueError("invalid hourly axis")
            idx={t:i for i,t in enumerate(times)}
            bands={}
            for z,values in s["bands"].items():
                if len(values)!=len(times) or int(z)%50:
                    raise ValueError("invalid band series")
                def get(t):
                    v=values[idx[t]] if t in idx else None
                    if v is None:
                        return None
                    a,b=v["t_c"],v["tw_c"]
                    if not finite(a) or not finite(b) or b>a+0.1:
                        raise ValueError("invalid thermodynamics")
                    return [a,b]
                bands[z]=[get(t) for t in axis]
            stations[d]={"bands":bands,"model_surface_m":s["model_surface_m"]}
        models.append({"model":m["model"],"cycle":m["cycle"],"capture":m["captured_at"],
                       "record_sha256":m["record_sha256"],"stations":stations})
    return {"schema":"alp-dynamic/1","axis":axis,"models":models,"domains":domain,
            "source_sha256":{k:digest(v) for k,v in raw.items()},
            "method":"vertical interpolation between 50 m bands only; no horizontal interpolation",
            "calibrated":False,"actual_production":None,"opening_probability":None}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("mesh","micro","forecast","topology","out"):
        p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args()
    out=align({k:getattr(a,k).read_bytes() for k in ("mesh","micro","forecast","topology")})
    a.out.write_text(json.dumps(out,allow_nan=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps({"hours":len(out["axis"]),"pistes":len(out["domains"]),"models":[{"model":m["model"],"known_band_hours":sum(v is not None for s in m["stations"].values() for b in s["bands"].values() for v in b)} for m in out["models"]]}))


if __name__=="__main__":
    main()
