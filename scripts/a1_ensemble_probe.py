#!/usr/bin/env python3
"""A1 experimental current ensemble probe; no official matching or skill claim."""
import argparse
import json
import re
import tempfile
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import nwp_station_probe as p
import nwp_station_archive as archive
import nwp_archivo_release as arc
import pirineo_meta as pm
from ledger_a1_probabilistic import probability

MODELS={"ecmwf_ifs025_ensemble":51,"ncep_gefs_seamless":31,"dwd_icon_eu_eps":40}
URL="https://ensemble-api.open-meteo.com/v1/ensemble"
KIND="A1_EXPERIMENTAL_ENSEMBLE_PROBE"
UTC=timezone.utc
HOUR=timedelta(hours=1)
FIELDS={"temperature_2m":"°C","precipitation":"mm"}
ATTRIBUTION="Open-Meteo CC BY 4.0; ECMWF, NOAA/NCEP, DWD. Noncommercial research."


def dt(s):
    t=datetime.fromisoformat(s)
    if t.tzinfo is None:
        t=t.replace(tzinfo=UTC)
    if t.utcoffset()!=timedelta(0) or t.minute or t.second or t.microsecond:
        raise ValueError("invalid hourly label")
    return t


def keys(h,var,model,n):
    found={}
    for k,v in h.items():
        m=re.fullmatch(re.escape(var)+r"_member(\d+)(?:_([a-z0-9_]+))?",k)
        if m and m.group(2) in (None,model):
            key=int(m.group(1))
        elif k in (var,var+"_"+model):
            key="base"
        else:
            continue
        if key in found or not isinstance(v,list):
            raise ValueError("duplicate or invalid member")
        found[key]=v
    # Distinct base field is retained as its own label, not inferred to be member 0.
    if "base" in found and 0 in found:
        raise ValueError("ambiguous base/control roster")
    numbered=set(found)-{"base"}
    if len(found)!=n or numbered not in (set(range(n)),set(range(1,n+1)),set(range(1,n))):
        raise ValueError("unexpected member roster")
    return found


def response(raw,station,model,cut):
    d=json.loads(raw)
    if d.get("error") or d.get("utc_offset_seconds")!=0:
        raise ValueError("bad UTC response")
    loc=[d.get(k) for k in ("latitude","longitude","elevation")]
    if not all(p.finite(x) for x in loc) or p.distance_m(loc,(station["lat"],station["lon"]))>30000 or abs(loc[2]-station["alt_m"])>1:
        raise ValueError("location mismatch")
    h=d["hourly"];units=d["hourly_units"]
    ts=[dt(s) for s in h["time"]]
    if not ts or ts!=sorted(set(ts)):
        raise ValueError("invalid time axis")
    ix={t:i for i,t in enumerate(ts)}
    n=MODELS[model]
    fields={v:keys(h,v,model,n) for v in FIELDS}
    roster=sorted(fields["temperature_2m"],key=str)
    if set(roster)!=set(fields["precipitation"]):
        raise ValueError("variable roster mismatch")
    for v,series in fields.items():
        if any(len(x)!=len(ts) for x in series.values()):
            raise ValueError("bad series length")
        for mid in roster:
            suffix="" if mid=="base" else f"_member{mid:02d}"
            unit=units.get(v+suffix,units.get(v+suffix+"_"+model))
            if unit!=FIELDS[v]:
                raise ValueError("member unit mismatch")
    records=[]
    for t in ts:
        # Fixed 3h UTC windows to avoid treating interpolated IFS/GEFS hours as native.
        if t.hour%3 or t-3*HOUR<=cut:
            continue
        indices=[ix.get(t-k*HOUR) for k in (2,1,0)]
        if any(i is None for i in indices):
            continue
        rr=[[fields["precipitation"][m][i] for i in indices] for m in roster]
        if all(p.finite(v) and v>=0 for values in rr for v in values):
            values=[sum(v) for v in rr]
            records.append({"variable":"precipitation_3h_mm","valid_from":p.iso(t-3*HOUR),"valid_to":p.iso(t),
                            "members":values,"probabilities":{str(k):probability(values,k) for k in (1,5)}})
        values=[fields["temperature_2m"][m][ix[t]] for m in roster]
        if all(p.finite(v) for v in values):
            records.append({"variable":"temperature_c","valid_from":p.iso(t),"valid_to":p.iso(t+HOUR),"members":values})
    return {"member_ids":roster,"returned_location":loc,"records":records}


def meta_status(a,b,acquired):
    try:
        x,xa=p.run_from_metadata(a,acquired)
        y,ya=p.run_from_metadata(b,acquired)
        a,b=json.loads(a),json.loads(b)
        fields=("last_run_initialisation_time","last_run_availability_time","last_run_modification_time")
        if x!=y or xa is None or ya is None or any(not p.finite(a.get(k)) or a[k]!=b.get(k) for k in fields):
            return "UNVERIFIED",None
        return "STABLE_METADATA_NOT_PROVIDER_ATTESTED",p.iso(x)
    except Exception:
        return "UNVERIFIED",None


def capture(cid,code,out):
    archive.check_id(cid)
    with tempfile.TemporaryDirectory(prefix="a1-ensemble-") as tmp:
        root=Path(tmp)/"source";root.mkdir();(root/"indice").mkdir()
        started=p.iso(p.clock())
        report={"kind":KIND,"capture_id":cid,"as_of":started,"code_commit":code,"attribution":ATTRIBUTION,
                "campaign_started":False,"scoring_eligible":False,"stations":{}}
        stations=p.select_stations()
        for model in MODELS:
            for s in stations:
                sid=s["station_id"];stem=model+"-"+sid
                row={"model":model,"station_id":sid,"status":"UNKNOWN"}
                report["stations"][stem]=row
                try:
                    metaurl=pm._meta_url(model)
                    before=p.get_bytes(metaurl);(root/(stem+"-before.json")).write_bytes(before)
                    q={"latitude":s["lat"],"longitude":s["lon"],"elevation":s["alt_m"],"cell_selection":"nearest",
                       "models":model,"hourly":",".join(FIELDS),"timezone":"UTC","forecast_days":3}
                    url=URL+"?"+urllib.parse.urlencode(q)
                    raw=p.get_bytes(url);acquired=p.clock()
                    (root/(stem+"-raw.json")).write_bytes(raw)
                    after=p.get_bytes(metaurl);(root/(stem+"-after.json")).write_bytes(after)
                    cut=p.clock()
                    status,run=meta_status(before,after,cut)
                    result=response(raw,s,model,cut)
                    archive.dump(root/(stem+"-windows.json"),result)
                    row.update(status="CAPTURED_DIAGNOSTIC",metadata_status=status,run_reported_at=run,
                               acquired_at=p.iso(acquired),cutoff_at=p.iso(cut),url=url,metadata_url=metaurl,
                               raw_sha256=p.sha256(raw),member_count=len(result["member_ids"]),windows=len(result["records"]))
                except Exception as exc:
                    row["error_type"]=type(exc).__name__
        archive.dump(root/"report.json",report)
        archive.dump(root/"indice"/f"{cid}.json",{"capture_id":cid,"captura_utc":started,"kind":KIND})
        tar,man=arc.empaquetar(root,Path(out))
        if arc.verificar(tar,man):
            raise ValueError("integrity failure")
        m=json.loads(man.read_bytes());m.update(kind=KIND,clase="EXPERIMENTAL_DIAGNOSTIC",attribution=ATTRIBUTION)
        man.write_text(json.dumps(m,sort_keys=True,indent=2)+"\n")
        archive.outvar("manifest_sha",p.sha256(man.read_bytes()))
        print(json.dumps(report,sort_keys=True))
        return 0 if any(x["status"]=="CAPTURED_DIAGNOSTIC" for x in report["stations"].values()) else 2


def main():
    a=argparse.ArgumentParser()
    a.add_argument("--id",required=True);a.add_argument("--code-sha",required=True);a.add_argument("--out",required=True)
    v=a.parse_args()
    return capture(v.id,v.code_sha,v.out)


if __name__=="__main__":
    raise SystemExit(main())
