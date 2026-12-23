#!/usr/bin/env python3
"""RC4-A/C: frozen station forecasts and strictly matched XEMA period means."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

from alp_microclimate import column, dew, interpolate, wet_bulb_psychro, field
from alp_xema import STATIONS as ORIGINAL_STATIONS, fetch
from nwp_station_probe import get_bytes, run_from_metadata, distance_m

UTC=timezone.utc
HOUR=timedelta(hours=1)
HALF=timedelta(minutes=30)
STATIONS={**ORIGINAL_STATIONS,"ZD":{"name":"la Tosa d'Alp","lat":42.32213,"lon":1.89716,"elevation_m":2478}}
MODELS=("ecmwf_ifs025","ncep_gfs025","icon_eu")
# Single Runs uses icon_eu, but its advertised metadata uses the DWD dataset ID.
META_COMPONENT={"ecmwf_ifs025":"ecmwf_ifs025","ncep_gfs025":"ncep_gfs025","icon_eu":"dwd_icon_eu"}
LEVELS=(1000,925,850,800,750,700,650,600,500)
FIELDS=("temperature_2m","relative_humidity_2m","dew_point_2m","surface_pressure")
FIELDS+=tuple(f"{v}_{p}hPa" for p in LEVELS for v in ("temperature","relative_humidity","geopotential_height"))
CODES={"32":("Temperatura","°C"),"33":("Humitat relativa","%"),"34":("Pressió atmosfèrica","hPa")}
ENDPOINT="https://single-runs-api.open-meteo.com/v1/forecast"
META="https://api.open-meteo.com/data/{}/static/meta.json"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()


def utc(value,source_naive=False):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None and source_naive:
        dt=dt.replace(tzinfo=UTC)
    if dt.utcoffset()!=timedelta(0):
        raise ValueError("UTC required")
    return dt


def finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def clock():
    return datetime.now(UTC)


def surface(row,model,i):
    n=len(row["hourly"]["time"])
    t=field(row,model,"temperature_2m",i,n,("°C","C"))
    rh=field(row,model,"relative_humidity_2m",i,n,("%",))
    td=field(row,model,"dew_point_2m",i,n,("°C","C"))
    p=field(row,model,"surface_pressure",i,n,("hPa",))
    if td is None:
        td=dew(t,rh)
    tw=psychro(t,td,p)
    return t,tw


def psychro(t,td,p):
    if not all(finite(v) for v in (t,td,p)) or not -100<t<60 or not -110<td<=t+0.1 or not 200<p<=1100:
        return None
    v=wet_bulb_psychro(t,min(t,td),p)
    return v if finite(v) else None


def derive(row,station,model,run,cutoff):
    loc=(row.get("latitude"),row.get("longitude"))
    z=row.get("elevation")
    if row.get("utc_offset_seconds")!=0 or not all(finite(x) for x in (*loc,z)):
        raise ValueError("invalid returned coordinates or UTC")
    if not -90<=loc[0]<=90 or not -180<=loc[1]<=180 or not -500<z<9000 or distance_m(loc,(station["lat"],station["lon"]))>30000:
        raise ValueError("returned location outside study tolerance")
    times=[utc(t,True) for t in row["hourly"]["time"]]
    if not times or any(b-a!=HOUR for a,b in zip(times,times[1:])):
        raise ValueError("non-contiguous hourly forecast")
    values=[]
    for i,t in enumerate(times):
        if t<=cutoff or t<run or t>cutoff+timedelta(days=3):
            values.append(None)
            continue
        raw_t,raw_tw=surface(row,model,i)
        fixed=raw_t-0.0065*(station["elevation_m"]-z) if finite(raw_t) else None
        dyn=interpolate(column(row,model,i),station["elevation_m"]+2)
        values.append({"temperature_c":{"raw":raw_t,"fixed":fixed,"vertical":dyn["t_c"] if dyn else None},
                       "wet_bulb_c":{"raw":raw_tw,"vertical":dyn["tw_c"] if dyn else None}})
    out=[]
    for i,(a,b) in enumerate(zip(values,values[1:])):
        if a is None or b is None:
            continue
        for var in a:
            # Approximate period mean from the two instantaneous endpoints.
            variants={k:(a[var][k]+b[var][k])/2 for k in a[var]
                      if finite(a[var][k]) and finite(b[var][k])}
            if variants:
                out.append({"variable":var,"valid_from":times[i].isoformat(),"valid_to":times[i+1].isoformat(),"variants":variants})
    return {"returned_location":[*loc,z],"records":out}


def acquire(out,get=get_bytes,now=clock):
    out.mkdir(parents=True,exist_ok=False)
    receipt={"schema":"alp-rc4-stations/1","models":{},"stations":STATIONS,
             "source":"Open-Meteo Single Runs API; explicit requested cycle, not provider-attested",
             "campaign_started":False,"calibrated":False}
    for model in MODELS:
        m={"stations":{}}
        receipt["models"][model]=m
        try:
            raw=get(META.format(META_COMPONENT[model]))
            acquired=now()
            run,_=run_from_metadata(raw,acquired)
            name=model+"-meta.json"
            (out/name).write_bytes(raw)
            m.update(cycle=run.isoformat(),meta_acquired_at=acquired.isoformat(),meta_sha256=digest(raw))
        except Exception as exc:
            m["error_type"]=type(exc).__name__
            continue
        for sid,s in STATIONS.items():
            entry={"state":"UNKNOWN"}
            m["stations"][sid]=entry
            url=ENDPOINT+"?"+urlencode({"latitude":s["lat"],"longitude":s["lon"],"elevation":"nan",
                 "cell_selection":"nearest","models":model,"run":run.strftime("%Y-%m-%dT%H:%M"),
                 "hourly":",".join(FIELDS),"timezone":"UTC","forecast_days":4})
            try:
                raw=get(url)
                cutoff=now()
                if not run<=acquired<=cutoff<=run+timedelta(hours=36):
                    raise ValueError("ineligible capture chronology")
                name=f"{model}-{sid}.json"
                (out/name).write_bytes(raw)
                entry.update(url=url,raw_file=name,raw_sha256=digest(raw),captured_at=cutoff.isoformat())
                derived=derive(json.loads(raw),s,model,run,cutoff)
                entry.update(derived,state="CAPTURED" if derived["records"] else "UNKNOWN")
            except Exception as exc:
                entry["error_type"]=type(exc).__name__
    (out/"receipt.json").write_bytes(canonical(receipt))
    return receipt


def observations(raw,metadata,asof):
    meta=defaultdict(list)
    for r in json.loads(metadata):
        meta[str(r["codi_variable"])].append((r["nom_variable"],r["unitat"]))
    # Temperature validation does not depend on RH or pressure metadata.
    if meta["32"] != [CODES["32"]]:
        raise ValueError("XEMA temperature metadata differs from contract")
    grouped=defaultdict(list)
    counts=Counter()
    for r in json.loads(raw):
        sid,code=r["codi_estacio"],str(r["codi_variable"])
        if sid not in STATIONS or code not in CODES:
            continue
        t=utc(r["data_lectura"],True)
        if t.minute not in (0,30) or t.second or t.microsecond or r.get("codi_base")!="SH":
            counts["INVALID_INTERVAL"]+=1
            continue
        grouped[sid,t,code].append(r)
    result={}
    for sid,t,code in grouped:
        if code!="32" or t.minute!=0:
            continue
        if t+HOUR>asof-timedelta(hours=48):
            counts["NOT_MATURE"]+=1
            continue
        halves=[]
        for at in (t,t+HALF):
            values={}
            for c in CODES:
                rows=grouped.get((sid,at,c),[])
                if len(rows)!=1 or rows[0].get("codi_estat")!="V":
                    continue
                try:
                    v=float(rows[0]["valor_lectura"])
                except (ValueError,TypeError,KeyError):
                    continue
                if math.isfinite(v):
                    values[c]=(v,digest(canonical(rows[0])))
            halves.append(values)
        if not all("32" in v and -100<v["32"][0]<60 for v in halves):
            counts["MISSING_VALID_T"]+=1
            continue
        result[sid,t,"temperature_c"]={"value":sum(v["32"][0] for v in halves)/2,"row_hashes":[v["32"][1] for v in halves]}
        # A finite pressure and its unit do not establish the reference level.
        # The XEMA variable 34 reference is not independently verified.
        # Keep raw source rows; do not generate observational Tw targets.
        counts["TW_BLOCKED_PRESSURE_REFERENCE_UNVERIFIED"]+=1
    return result,dict(counts)


def match(folder,raw,metadata,asof,published,expected_sha):
    # Caller must independently verify artifact publication time and checksum.
    receipt_raw=(folder/"receipt.json").read_bytes()
    if digest(receipt_raw)!=expected_sha:
        raise ValueError("forecast receipt hash mismatch")
    receipt=json.loads(receipt_raw)
    if receipt["schema"]!="alp-rc4-stations/1" or receipt["stations"]!=STATIONS:
        raise ValueError("station receipt mismatch")
    if published>asof:
        raise ValueError("future publication")
    obs,counts=observations(raw,metadata,asof)
    pairs=[]
    seen=set()
    for model,m in receipt["models"].items():
        if model not in MODELS or "cycle" not in m:
            continue
        run=utc(m["cycle"])
        meta=(folder/(model+"-meta.json")).read_bytes()
        meta_at=utc(m["meta_acquired_at"])
        if digest(meta)!=m["meta_sha256"] or run_from_metadata(meta,meta_at)[0]!=run:
            raise ValueError("metadata identity mismatch")
        for sid,s in m["stations"].items():
            if s["state"]!="CAPTURED":
                continue
            if sid not in STATIONS or s["raw_file"]!=f"{model}-{sid}.json":
                raise ValueError("station file identity mismatch")
            src=(folder/s["raw_file"]).read_bytes()
            if digest(src)!=s["raw_sha256"]:
                raise ValueError("source digest mismatch")
            cutoff=utc(s["captured_at"])
            if not run<=meta_at<=cutoff<=published or cutoff-run>timedelta(hours=36):
                raise ValueError("unverified chronological order")
            d=derive(json.loads(src),STATIONS[sid],model,run,cutoff)
            if d["records"]!=s["records"] or d["returned_location"]!=s["returned_location"]:
                raise ValueError("derived receipt mismatch")
            for r in d["records"]:
                a,b=utc(r["valid_from"]),utc(r["valid_to"])
                if not published<a or b>asof-timedelta(hours=48):
                    continue
                o=obs.get((sid,a,r["variable"]))
                expected={"raw","fixed","vertical"} if r["variable"]=="temperature_c" else {"raw","vertical"}
                if not o or set(r["variants"])!=expected:
                    continue
                identity=(model,sid,run.isoformat(),r["variable"],r["valid_from"])
                if identity in seen:
                    raise ValueError("duplicate match identity")
                seen.add(identity)
                pairs.append({**r,"station":sid,"model":model,"cycle":run.isoformat(),"observation":o,
                              "lead_h":(a-run).total_seconds()/3600,"forecast_receipt_sha256":expected_sha})
    return {"schema":"alp-rc4-match/1","as_of":asof.isoformat(),"published_at_caller_verified":published.isoformat(),
            "observations_sha256":digest(raw),"metadata_sha256":digest(metadata),
            "pairs":pairs,"qc_counts":counts,"pressure_reference_verified":False,
            "observed_tw_status":"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED","skill_verified":False}


def window_metrics(snapshot):
    """Four contiguous hourly period-mean Tw targets; common known variants only."""
    groups=defaultdict(dict)
    for r in snapshot["pairs"]:
        if r["variable"]!="wet_bulb_c":
            continue
        a,b=utc(r["valid_from"]),utc(r["valid_to"])
        if b-a!=HOUR or set(r["variants"])!={"raw","vertical"}:
            raise ValueError("ineligible wet bulb pair")
        key=(r["model"],r["station"],r["cycle"])
        if a in groups[key]:
            raise ValueError("duplicate wet bulb window")
        groups[key][a]=r
    results=defaultdict(lambda:{"n_common":0,"raw":{"TP":0,"FP":0,"FN":0,"TN":0},
                                "vertical":{"TP":0,"FP":0,"FN":0,"TN":0}})
    for (model,station,_cycle),rows in groups.items():
        for a in sorted(rows):
            seq=[rows.get(a+i*HOUR) for i in range(4)]
            if any(r is None for r in seq):
                continue
            lead=seq[0]["lead_h"]
            band="0-24" if lead<24 else "24-72" if lead<72 else "72+"
            for threshold in (-2,-4):
                z=results[model,station,band,threshold]
                z["n_common"]+=1
                observed=all(r["observation"]["value"]<=threshold for r in seq)
                for variant in ("raw","vertical"):
                    predicted=all(r["variants"][variant]<=threshold for r in seq)
                    key="TP" if predicted and observed else "FP" if predicted else "FN" if observed else "TN"
                    z[variant][key]+=1
    return [{"model":k[0],"station":k[1],"lead_bin":k[2],"threshold_c":k[3],**v}
            for k,v in sorted(results.items())]


def metrics(snapshot):
    if any(r["variable"]=="wet_bulb_c" for r in snapshot["pairs"]):
        raise ValueError("observational Tw scoring blocked: XEMA pressure reference unverified")
    groups=defaultdict(list)
    for r in snapshot["pairs"]:
        lead=r["lead_h"]
        band="0-24" if lead<24 else "24-72" if lead<72 else "72+"
        groups[r["model"],r["station"],r["variable"],band].append(r)
    out=[]
    for key,rows in sorted(groups.items()):
        variants={}
        for v in rows[0]["variants"]:
            errors=[r["variants"][v]-r["observation"]["value"] for r in rows]
            variants[v]={"bias":sum(errors)/len(errors),"mae":sum(map(abs,errors))/len(errors),
                         "rmse":math.sqrt(sum(x*x for x in errors)/len(errors))}
        out.append({"model":key[0],"station":key[1],"variable":key[2],"lead_bin":key[3],
                    "n_common":len(rows),"variants":variants})
    return {"groups":out,"matched_windows":len(snapshot["pairs"]),"skill_verified":False,
            "wet_bulb_window_contingency":[],
            "pressure_reference_verified":False,
            "observed_tw_status":"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED",
            "note":"descriptive common samples and overlapping four-hour mean windows; no independent event or holdout validation; not machine production"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("capture")
    a.add_argument("--out",type=Path,required=True)
    b=sub.add_parser("observations")
    b.add_argument("--out",type=Path,required=True)
    b.add_argument("--since",help="UTC start of the query; default: the last seven days")
    c=sub.add_parser("match")
    for k in ("forecast","measurements","metadata","out"):
        c.add_argument("--"+k,type=Path,required=True)
    c.add_argument("--published-at",required=True)
    c.add_argument("--receipt-sha256",required=True)
    args=p.parse_args()
    if args.cmd=="capture":
        r=acquire(args.out)
        summary={m:{s:{"state":v["state"],"records":len(v.get("records",[])),
                           "full_temperature":sum(x["variable"]=="temperature_c" and set(x["variants"])=={"raw","fixed","vertical"} for x in v.get("records",[])),
                           "full_tw":sum(x["variable"]=="wet_bulb_c" and set(x["variants"])=={"raw","vertical"} for x in v.get("records",[]))}
                        for s,v in x["stations"].items()} for m,x in r["models"].items()}
        print(json.dumps({"models":summary,"receipt_sha256":digest((args.out/"receipt.json").read_bytes()),"skill_verified":False}))
        return 0 if any(v["records"] for m in summary.values() for v in m.values()) else 1
    if args.cmd=="observations":
        start=utc(args.since) if args.since else clock()-timedelta(days=7)
        if start>=clock():
            raise ValueError("observation start is in the future")
        lower=start.strftime("%Y-%m-%dT%H:%M:%S")
        # Narrow variable set to avoid silently truncated response.
        args.out.mkdir(parents=True,exist_ok=False)
        rows=[]
        for sid in STATIONS:
            raw,_=fetch("nzvn-apee",{"$where":f"codi_estacio = '{sid}' AND codi_variable in ('32','33','34') AND data_lectura >= '{lower}'",
                                          "$limit":"5000","$order":"data_lectura,codi_variable"})
            a=json.loads(raw)
            if not isinstance(a,list) or len(a)>=5000:
                raise ValueError("truncated observation response")
            (args.out/(sid+".json")).write_bytes(raw)
            rows.extend(a)
        meta,_=fetch("4fb2-n3yi",{"$limit":"1000"})
        (args.out/"variables.json").write_bytes(meta)
        (args.out/"measurements.json").write_bytes(canonical(rows))
        obs,counts=observations(canonical(rows),meta,clock())
        print(json.dumps({"rows":len(rows),"admissible_hourly_targets":len(obs),"qc_counts":counts,"matched_pairs":0,
                          "pressure_reference_verified":False,
                          "observed_tw_status":"BLOCKED_PRESSURE_REFERENCE_UNVERIFIED"}))
        return 0
    raw,meta=args.measurements.read_bytes(),args.metadata.read_bytes()
    r=match(args.forecast,raw,meta,clock(),utc(args.published_at),args.receipt_sha256)
    args.out.write_bytes(canonical({**r,"metrics":metrics(r)}))
    print(json.dumps(metrics(r)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
