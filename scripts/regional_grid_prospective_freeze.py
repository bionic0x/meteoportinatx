#!/usr/bin/env python3
"""Prospective experimental evidence freeze; no observation pairing or campaign promotion."""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import regional_grid_ensemble as ens
import regional_grid_interval_replay as replay
import regional_grid_5d as grid
import regional_grid_phase as phase

UTC=dt.timezone.utc
RUNS={"ensemble":50473643489,"terrain":50491855240,"albedo":50492341656}

def sha(b):return hashlib.sha256(b).hexdigest()

def stamp(s):
    t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    return t

def before(start,requested,retrieved,frozen):
    if not stamp(requested)<=stamp(retrieved)<=frozen<start:
        raise ValueError("not a prospective receipt")

def checked(src,rec):
    name=rec["file"]
    if Path(name).name!=name:raise ValueError("invalid file path")
    raw=(src/name).read_bytes()
    if sha(raw)!=rec["sha256"]:raise ValueError("raw evidence mismatch")
    return name,raw

def copy_bytes(out,name,raw,files):
    path=out/name
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError("duplicate freeze path")
    path.write_bytes(raw)
    files[name]=sha(raw)

def ensemble(src,out,frozen,files):
    raw=(src/"manifest.json").read_bytes();m=json.loads(raw)
    audit=replay.ensemble(src)
    if audit["manifest_sha256"]!=sha(raw):raise ValueError("manifest mismatch")
    periods={k:tuple(stamp(s) for s in v) for k,v in m["periods"].items()}
    first=min(a for a,b in periods.values())
    copy_bytes(out,"ensemble/manifest.json",raw,files)
    receipts={}
    for r in m["receipts"]:
        if "file" not in r:continue
        before(first,r["requested_utc"],r["retrieved_utc"],frozen)
        name,b=checked(src,r)
        copy_bytes(out,"ensemble/"+name,b,files)
        if r["status"]=="OK":
            for j in range(len(json.loads(b))):
                key=(r["model"],r["start"]+j)
                if key in receipts:raise ValueError("duplicate grid receipt")
                receipts[key]=r
    forecasts=[]
    for model,info in m["models"].items():
        for period,values in info["results"].items():
            start,end=periods[period]
            for i,v in enumerate(values):
                if v is None:continue
                receipt=receipts[(model,i)]
                if len(v["member_totals_cm"])!=ens.MODELS[model][0]:raise ValueError("incomplete members")
                forecasts.append({"target":"provider_accumulated_snowfall","unit":"cm","model":model,
                    "requested_point":m["points"][i],"native_location":info["locations"][i],"point_index":i,
                    "valid_from":start.isoformat(),"valid_to":end.isoformat(),
                    "source_retrieved_at":receipt["retrieved_utc"],"source_sha256":receipt["sha256"],
                    "cycle_utc":None,"members":v["member_totals_cm"],"observation_match":"NOT_ESTABLISHED"})
    return forecasts,audit["verified_receipts"]

def snowpack(terrain,albedo,out,frozen,files):
    tr=(terrain/"manifest.json").read_bytes();tm=json.loads(tr)
    ar=(albedo/"manifest.json").read_bytes();am=json.loads(ar)
    if tm["schema"]!="regional-terrain-snowpack/1" or am["source_manifest_sha256"]!=sha(tr) or tm["period"]!=am["period"]:raise ValueError("scenario lineage mismatch")
    start,end=map(stamp,tm["period"])
    copy_bytes(out,"terrain/manifest.json",tr,files)
    copy_bytes(out,"albedo/manifest.json",ar,files)
    receipts={}
    for r in tm["nodes"].values():
        if "file" not in r:continue
        before(start,r["requested_utc"],r["retrieved_utc"],frozen)
        name,b=checked(terrain,r)
        copy_bytes(out,"terrain/"+name,b,files)
        for sid,s in r["sites"].items():
            if s["state"]=="COMPLETE":receipts[sid]=r
    forecasts=[]
    for sid,s in am["sites"].items():
        if s["state"]!="COMPLETE":continue
        r=receipts[sid]
        if s["location"]!=r["location"]:raise ValueError("scenario location mismatch")
        site=r["sites"][sid]["terrain"]
        for mode,m in s["modes"].items():
            if m["complete_members"]!=phase.N or len(m["members"])!=phase.N:raise ValueError("incomplete scenarios")
            if len({v["member"] for v in m["members"]})!=phase.N:raise ValueError("duplicate member")
            for scenario in m["members"][0]["scenarios"]:
                for optics in ("fixed","dynamic"):
                    for variable,unit in (("depth_cm","cm"),("swe_mm","mm")):
                        values={v["member"]:v["scenarios"][scenario][optics][variable] for v in m["members"]}
                        if not all(grid.finite(v) and v>=0 for v in values.values()):raise ValueError("invalid forecast")
                        forecasts.append({"target":"conditional_final_"+variable,"unit":unit,"model":"ecmwf_ifs025_ensemble",
                            "site_reference":sid,"site_location":[site["lat"],site["lon"],site["dem_z_m"]],
                            "native_location":r["location"],"scenario":scenario,"radiation_mode":mode,"albedo_mode":optics,
                            "valid_from":start.isoformat(),"valid_to":end.isoformat(),"source_retrieved_at":r["retrieved_utc"],
                            "source_sha256":r["sha256"],"cycle_utc":None,"members":values,
                            "observation_match":"BLOCKED_HYPOTHETICAL_INITIAL_STATE"})
    return forecasts

def freeze(e,t,a,out):
    frozen=dt.datetime.now(UTC)
    out.mkdir(parents=True,exist_ok=False)
    files={}
    forecasts,receipts=ensemble(e,out,frozen,files)
    scenarios=snowpack(t,a,out,frozen,files)
    rows=forecasts+scenarios
    if not forecasts or not scenarios:raise ValueError("missing forecast family")
    ids=set()
    for r in rows:
        key=sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
        if key in ids:raise ValueError("duplicate forecast identity")
        ids.add(key);r["record_sha256"]=key
    raw=(json.dumps(rows,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
    copy_bytes(out,"forecasts.json",raw,files)
    report={"schema":"regional-prospective-freeze/1","frozen_at":frozen.isoformat(),"source_runs":RUNS,
        "forecast_records":len(rows),"ensemble_grid_records":len(forecasts),"conditional_snowpack_records":len(scenarios),
        "verified_ensemble_receipts":receipts,"records_by_target":dict(Counter(r["target"] for r in rows)),
        "model_cycle_attested":False,"observation_pairs":0,"calibrated":False,"operational_campaign":False,
        "durable_remote_store_verified":False,"file_sha256":files,
        "note":"Prospective local-clock freeze, immutable run artifact with bounded retention, not external notarization or Drive persistence. Multiple requested points can share native nodes; not independent samples. Conditional initial states cannot be scored as actual snowpack. Provider snowfall is not observed total depth."}
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps({**report,"file_sha256":None,"frozen_files":len(files),"forecasts_sha256":files["forecasts.json"]},ensure_ascii=False))
def selftest():
    s=stamp("2026-12-20T00:00:00Z")
    before(s,"2026-12-19T12:00:00Z","2026-12-19T12:01:00Z",stamp("2026-12-19T13:00:00Z"))
    try:before(s,"2026-12-19T12:00:00Z","2026-12-19T12:01:00Z",s)
    except ValueError:pass
    else:raise AssertionError("late freeze accepted")
    print("prospective freeze selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("ensemble","terrain","albedo","out"):p.add_argument("--"+k,type=Path,default=Path(k))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:freeze(a.ensemble,a.terrain,a.albedo,a.out)
