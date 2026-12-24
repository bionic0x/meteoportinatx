"""Shared resource scenario using frozen GEO05 meteorological gates; no real capacities."""
import argparse
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile
from alp_radiation_preserve import download_original
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch

PIN=(17455518838,17437,"a01e6c9befaaf322cb7e67fbd4f3ecd92230221dd6574f7ec033a7136cdcb197")
RECEIPT="96045ed24a0c293ac407abe3631ee1e23fe0ef14b688061275f772d655ab765b"
# Explicit synthetic sensitivity scenarios, not Grandvalira installed capacities.
CAPACITY={"low":(100.,120.,10.,2.,12.,100.),"medium":(400.,480.,40.,8.,48.,250.),"high":(800.,960.,80.,16.,96.,500.)}

def simulate(rows,threshold,wind,capacity):
    storage,cap,reserve,refill,withdrawal,power=capacity
    reservoir=Reservoir(storage,cap,reserve,refill,withdrawal)
    circuit=Circuit("shared",withdrawal,100.,.75,power)
    roster={}
    for s in rows:
        c=s["candidate"]
        gates=[g for g in s["gates"] if g["threshold_c"]==threshold and g["wind_limit_ms"]==wind]
        if len(gates)!=1 or len(gates[0]["states"])!=6 or c in roster:raise ValueError("gate identity")
        roster[c]=gates[0]["states"]
    if len(roster)!=28:raise ValueError("candidate roster")
    hours=[];totals={k:0. for k in ("withdrawal_m3","energy_kwh","refill_m3","spill_m3","retained_kg","loss_kg")}
    for h in range(6):
        # Rotate deterministic priority to avoid permanently privileging lexicographically early IDs.
        ids=sorted(roster);ids=ids[h:]+ids[:h]
        eligible=[c for c in ids if roster[c][h]=="SAMPLED_ELIGIBLE"]
        unknown=[c for c in ids if roster[c][h]=="UNKNOWN"]
        requests=[Request(c,"shared",10.,2.,5.,.7,i) for i,c in enumerate(eligible)]
        d=dispatch(reservoir,[circuit],requests,power);reservoir=replace(reservoir,storage_m3=d["storage_end_m3"])
        if any(a["id"] not in eligible for a in d["allocations"]):raise ArithmeticError("gate bypass")
        d["retained_kg"]=sum(a["retained_kg"] for a in d["allocations"]);d["loss_kg"]=sum(a["loss_kg"] for a in d["allocations"])
        for k in totals:totals[k]+=d[k]
        hours.append({"lead_h":h,"eligible":len(eligible),"unknown":unknown,"active":sum(a["water_m3"]>0 for a in d["allocations"]),"dispatch":d})
    if abs(storage+totals["refill_m3"]-totals["spill_m3"]-totals["withdrawal_m3"]-reservoir.storage_m3)>1e-8 or abs(totals["withdrawal_m3"]*1000-totals["retained_kg"]-totals["loss_kg"])>1e-6:raise ArithmeticError("closure")
    return {"threshold_c":threshold,"wind_limit_ms":wind,"capacity":capacity,"hours":hours,"totals":totals,"storage_end_m3":reservoir.storage_m3,"unknown_slots":sum(len(x["unknown"]) for x in hours),"actual_production":None,"operational":False}

def replay():
    aid,n,h=PIN;raw=download_original(aid)
    if len(raw)!=n or sha256(raw).hexdigest()!=h:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or z.namelist()!=["geo05.json"]:raise ValueError("archive CRC")
        b=z.read("geo05.json")
    if sha256(b).hexdigest()!=RECEIPT:raise ValueError("receipt identity")
    d=json.loads(b)
    if d["missing"] or d["operational"] or d["source_fields"]!=41:raise ValueError("source support")
    results={name:[simulate(d["scenarios"],t,w,c) for t in (-2.,-4.) for w in (6.,10.)] for name,c in CAPACITY.items()}
    return {"schema":"geo05-shared-resource-shadow/1","results":results,"source_artifact":aid,"actual_capacity_verified":False,"actual_production":None,"operational":False,"note":"UNKNOWN candidates excluded conservatively. Feasible shared-resource sensitivity on synthetic single circuit, not network pressure solution or installed capacities."}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.write_text(json.dumps(d,sort_keys=True,allow_nan=False,indent=2)+"\n")
    print(json.dumps({k:[{"threshold":r["threshold_c"],"wind":r["wind_limit_ms"],"totals":r["totals"],"unknown_slots":r["unknown_slots"]} for r in v] for k,v in d["results"].items()}))
