#!/usr/bin/env python3
"""Prospectively reaggregate frozen ensemble hourly snowfall to SMA 06 UTC windows."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import regional_grid_ensemble as ens
import regional_grid_5d as grid

UTC=dt.timezone.utc
SOURCE_RUN=50495417684
FORECAST_SHA="3eceed9cc656ec0b8006004c2930fd047a65e8b342e9258d43aa03e7f5667de0"
START=dt.datetime(2026,12,20,6,tzinfo=UTC)
PERIODS=[(START+dt.timedelta(days=i),START+dt.timedelta(days=i+1)) for i in range(3)]

def sha(b):return hashlib.sha256(b).hexdigest()

def stamp(s):
    t=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if t.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    return t

def checked(root,name,digest):
    p=Path(name)
    if p.is_absolute() or ".." in p.parts:raise ValueError("unsafe source path")
    b=(root/p).read_bytes()
    if sha(b)!=digest:raise ValueError("source digest mismatch: "+name)
    return b

def identity(r):
    return sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())

def collect(root,frozen):
    mr=(root/"manifest.json").read_bytes()
    m=json.loads(mr)
    if m["schema"]!="regional-prospective-freeze/1" or m["forecast_records"]!=1340:raise ValueError("unexpected source")
    if len(m["file_sha256"])!=42 or m["file_sha256"]["forecasts.json"]!=FORECAST_SHA:raise ValueError("source inventory mismatch")
    old_freeze=stamp(m["frozen_at"])
    if not old_freeze<=frozen<START:raise ValueError("not a prospective 06 UTC freeze")
    for path,digest in m["file_sha256"].items():checked(root,path,digest)
    em=json.loads(checked(root,"ensemble/manifest.json",m["file_sha256"]["ensemble/manifest.json"]))
    if em["points"]!=[list(p) for p in grid.POINTS]:raise ValueError("point grid mismatch")
    for model,(n,_) in ens.MODELS.items():
        if em["models"][model]["expected_members"]!=n:raise ValueError("roster mismatch")
    groups=defaultdict(list);missing=Counter();seen=set();receipts=0
    for rec in em["receipts"]:
        if "file" not in rec:continue
        model=rec["model"];n=ens.MODELS[model][0]
        if Path(rec["file"]).name!=rec["file"]:raise ValueError("invalid receipt filename")
        key="ensemble/"+rec["file"]
        if m["file_sha256"].get(key)!=rec["sha256"]:raise ValueError("receipt lineage mismatch")
        data=json.loads(checked(root,key,rec["sha256"]));receipts+=1
        if not stamp(rec["requested_utc"])<=stamp(rec["retrieved_utc"])<=old_freeze:raise ValueError("source receipt timing")
        if rec["status"]!="OK":continue
        if not isinstance(data,list) or len(data)!=5:raise ValueError("batch mismatch")
        for j,r in enumerate(data):
            i=rec["start"]+j
            if (model,i) in seen:raise ValueError("duplicate requested point")
            seen.add((model,i))
            loc=[r.get(k) for k in ("latitude","longitude","elevation")]
            if not all(grid.finite(v) for v in loc) or loc!=em["models"][model]["locations"][i]:
                missing[(model,"invalid_location")]+=1;continue
            try:ts,mem=ens.member_series(r,model,n)
            except (KeyError,ValueError,TypeError):
                missing[(model,"invalid_roster")]+=1;continue
            # Reproduce original windows before deriving new ones.
            for k,window in em["periods"].items():
                a,b=map(stamp,window)
                if ens.summarize(ts,mem,a,b)!=em["models"][model]["results"][k][i]:
                    raise ValueError("original accumulation mismatch")
            for start,end in PERIODS:
                v=ens.summarize(ts,mem,start,end)
                if v is None:
                    missing[(model,end.isoformat())]+=1;continue
                g=(model,tuple(loc[:2]),end.isoformat())
                groups[g].append({"location":loc,"point_index":i,"requested_point":em["points"][i],
                    "source_sha256":rec["sha256"],"source_retrieved_at":rec["retrieved_utc"],"stats":v})
    records=[];conflicts=[];coverage=Counter()
    for (model,coords,end),aliases in sorted(groups.items()):
        r=aliases[0]
        if any(a["location"]!=r["location"] or a["stats"]!=r["stats"] for a in aliases):
            conflicts.append({"model":model,"coordinates":coords,"valid_to":end,"aliases":len(aliases)})
            continue
        row={"target":"provider_accumulated_snowfall","unit":"cm","model":model,
             "native_location":r["location"],"valid_to":end,
             "valid_from":(stamp(end)-dt.timedelta(days=1)).isoformat(),
             "members":r["stats"]["member_totals_cm"],
             "quantiles":{k:r["stats"][k] for k in ("p10","p50","p90")},
             "aliases":[{k:a[k] for k in ("point_index","requested_point","source_sha256","source_retrieved_at")} for a in aliases],
             "cycle_utc":None,"observation_match":"BLOCKED_STATION_AND_REPRESENTATIVENESS"}
        row["record_sha256"]=identity(row);records.append(row)
        coverage[(model,end)]+=1
    if not records:raise ValueError("no complete native nodes")
    return {"schema":"regional-sma-06utc-freeze/1","source_run":SOURCE_RUN,
            "source_manifest_sha256":sha(mr),"source_forecasts_sha256":FORECAST_SHA,
            "frozen_at":frozen.isoformat(),"source_frozen_at":old_freeze.isoformat(),
            "periods":[[a.isoformat(),b.isoformat()] for a,b in PERIODS],
            "verified_receipts":receipts,"records":records,
            "coverage":[{"model":m,"valid_to":e,"native_nodes":n} for (m,e),n in sorted(coverage.items())],
            "missing":[{"model":m,"reason_or_window":e,"requested_points":n} for (m,e),n in sorted(missing.items())],
            "conflicts":conflicts,"paired_observations":0,"calibrated":False,
            "note":"Derived before all target windows from original hourly members; no live requests. Deduplicated by model and reported horizontal node; conflicting aliases blocked. Native model snowfall is not necessarily gauge or snow-board snowfall. No automatic station equivalence or scoring."}

def selftest():
    a=START;b=a+dt.timedelta(days=1)
    ts=[(a+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(25)]
    r=ens.summarize(ts,{0:[999]+[1]*24,1:[999]+[2]*24},a,b)
    assert r["member_totals_cm"]=={"0":24,"1":48}
    assert r["p50"]==36
    assert ens.summarize(ts[:-1],{0:[1]*24},a,b) is None
    print("06 UTC alignment selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("frozen"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-06utc"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:
        r=collect(a.source,dt.datetime.now(UTC))
        a.out.mkdir(parents=True,exist_ok=False)
        b=(json.dumps(r,ensure_ascii=False,allow_nan=False)+"\n").encode()
        (a.out/"manifest.json").write_bytes(b)
        print(json.dumps({**r,"records":len(r["records"]),"manifest_sha256":sha(b)},ensure_ascii=False))
