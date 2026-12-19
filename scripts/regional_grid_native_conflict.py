#!/usr/bin/env python3
"""Forensic comparison of conflicting native ICON-EU series; never replace frozen data."""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
from pathlib import Path
import math
import regional_grid_masella_per_asset as per
import regional_grid_masella_native as base
import regional_grid_directional_sx as pilot

def compare(a,b,start,end):
    ha,hb=a["hourly"],b["hourly"]
    ia={t:i for i,t in enumerate(ha["time"])}
    ib={t:i for i,t in enumerate(hb["time"])}
    times=sorted(set(ia)&set(ib))
    target=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(1,25)]
    report={"axis_identical":ha["time"]==hb["time"],"hours_a":len(ia),"hours_b":len(ib),
            "common_hours":len(times),"target_axis_complete":all(t in ia and t in ib for t in target),
            "missing_target_hours":[t for t in target if t not in ia or t not in ib],
            "fields_only_a":sorted(set(ha)-set(hb)),"fields_only_b":sorted(set(hb)-set(ha)),
            "units_identical":a["hourly_units"]==b["hourly_units"],"fields":{}}
    for k in sorted((set(ha)&set(hb))-{"time"}):
        diffs=[];target_diffs=[];numeric=[];null_changes=0
        for t in times:
            x,y=ha[k][ia[t]],hb[k][ib[t]]
            if x==y:continue
            diffs.append(t)
            if t in target:target_diffs.append(t)
            if pilot.grid.finite(x) and pilot.grid.finite(y):numeric.append(abs(x-y))
            if (x is None)!=(y is None):null_changes+=1
        if diffs:
            report["fields"][k]={"different_hours":len(diffs),"different_target_hours":len(target_diffs),
                                 "first":diffs[0],"last":diffs[-1],
                                 "max_abs_delta":max(numeric) if numeric else None,"null_changes":null_changes}
    report["target_equal"]=(report["target_axis_complete"] and report["units_identical"] and
                            not report["fields_only_a"] and not report["fields_only_b"] and
                            not any(v["different_target_hours"] for v in report["fields"].values()))
    return report

def run(src,out):
    mr=(src/"manifest.json").read_bytes();m=json.loads(mr)
    if m["schema"]!="regional-masella-native-per-asset/1":raise ValueError("wrong source schema")
    start,end=map(dt.datetime.fromisoformat,m["period"])
    if end-start!=dt.timedelta(hours=24) or any(t.utcoffset()!=dt.timedelta(0) for t in (start,end)):
        raise ValueError("invalid period")
    report={"schema":"regional-native-conflict-forensic/1","source_manifest_sha256":pilot.sha(mr),"period":m["period"],
            "models":{},"cycle_verified":False,"operational":False,
            "note":"Compare immutable native series, retain every conflicting variant. Even exact target-window equality does not establish a common initialization cycle. No admission override."}
    for model,r in m["models"].items():
        groups=defaultdict(dict);seen=set();verified=0
        for rec in r["receipts"]:
            if not rec.get("file"):continue
            if Path(rec["file"]).name!=rec["file"]:raise ValueError("unsafe filename")
            raw=(src/rec["file"]).read_bytes()
            if pilot.sha(raw)!=rec["sha256"]:raise ValueError("receipt digest mismatch")
            ids=rec["requested_ids"];rows=per.unpack(raw,len(ids))
            verified+=1
            for i,(aid,row) in enumerate(zip(ids,rows)):
                if aid in seen:raise ValueError("duplicate requested asset")
                seen.add(aid)
                saved=r["assets"][aid]
                if not saved.get("hourly_sha256"):continue
                norm,levels,h=per.canonical(row,model);loc=per.native(row)
                if h!=saved["hourly_sha256"] or list(loc)!=saved["location"] or saved["receipt_file"]!=rec["file"] or saved["response_index"]!=i:
                    raise ValueError("canonical lineage mismatch")
                v=groups[loc].setdefault(h,{"row":norm,"members":[],"receipts":[]})
                v["members"].append(aid)
                v["receipts"].append({"file":rec["file"],"index":i,"requested_at":rec["requested_at"],"retrieved_at":rec["retrieved_at"],
                                      "asset_id":aid,"requested_coordinate":rec["requested_coordinates"][i]})
        conflicts=[]
        for loc,variants in sorted(groups.items()):
            if len(variants)<2:continue
            hashes=sorted(variants)
            pairs=[]
            for i,h1 in enumerate(hashes):
                for h2 in hashes[i+1:]:
                    pairs.append({"a":h1,"b":h2,**compare(variants[h1]["row"],variants[h2]["row"],start,end)})
            conflicts.append({"location":loc,"variants":{h:{k:v for k,v in x.items() if k!="row"} for h,x in variants.items()},
                              "comparisons":pairs,"state":"CONFLICT_RETAINED"})
        if sorted([list(x) for x,v in groups.items() if len(v)>1])!=sorted(r["conflicting_locations"]):
            raise ValueError("conflict reproduction mismatch")
        report["models"][model]={"verified_receipts":verified,"native_locations":len(groups),"conflicts":conflicts}
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    for model,r in report["models"].items():
        print(json.dumps({"model":model,"verified_receipts":r["verified_receipts"],"native_locations":r["native_locations"],
                          "conflicts":[{**c,"variants":{h:{"count":len(v["members"]),"files":sorted({x["file"] for x in v["receipts"]}),
                                  "first_requested_at":min(x["requested_at"] for x in v["receipts"]),
                                  "last_retrieved_at":max(x["retrieved_at"] for x in v["receipts"])} for h,v in c["variants"].items()}}
                                       for c in r["conflicts"]]},ensure_ascii=False,allow_nan=False))

def selftest():
    start=dt.datetime(2026,12,20,tzinfo=dt.timezone.utc);end=start+dt.timedelta(hours=24)
    ts=[(start+dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(25)]
    a={"hourly":{"time":ts,"t":[1]*25},"hourly_units":{"t":"C"}}
    b={"hourly":{"time":ts,"t":[2]+[1]*24},"hourly_units":{"t":"C"}}
    assert compare(a,b,start,end)["target_equal"]
    b["hourly"]["t"][-1]=3
    r=compare(a,b,start,end)
    assert not r["target_equal"] and r["fields"]["t"]["different_target_hours"]==1
    print("Native conflict forensic selftest OK")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,default=Path("per-asset"))
    p.add_argument("--out",type=Path,default=Path("regional-native-conflict"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.source,a.out)
