"""Synthetic two-circuit resource sensitivity on fixed Grandvalira candidates."""
import argparse
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile
from alp_radiation_preserve import download_original
from alp_resource_constraints import Reservoir,Circuit,Request,dispatch
from arome_wcs_geo05_native_adapter import candidates

PIN=(17455518838,17437,"a01e6c9befaaf322cb7e67fbd4f3ecd92230221dd6574f7ec033a7136cdcb197")
RECEIPT="96045ed24a0c293ac407abe3631ee1e23fe0ef14b688061275f772d655ab765b"
# Hypothetical groups sorted by longitude, NOT actual hydraulic sectors.
CIRCUITS=(Circuit("west_fixture",24.,100.,.75,35.),Circuit("east_fixture",24.,300.,.70,65.))
def group(catalogue):
    ids=sorted(catalogue,key=lambda x:(catalogue[x]["lon"],x))
    if len(ids)!=28:raise ValueError("candidate roster")
    return {i:CIRCUITS[k//14].id for k,i in enumerate(ids)}

def simulate(scenarios,groups,threshold,wind):
    reservoir=Reservoir(400.,480.,40.,8.,48.);initial=reservoir.storage_m3
    states={}
    for s in scenarios:
        c=s["candidate"];a=[g for g in s["gates"] if g["threshold_c"]==threshold and g["wind_limit_ms"]==wind]
        if c in states or len(a)!=1 or len(a[0]["states"])!=6:raise ValueError("gate identity")
        states[c]=a[0]["states"]
    if set(states)!=set(groups):raise ValueError("group support")
    by={c.id:{"water_m3":0.,"energy_kwh":0.,"retained_kg":0.,"loss_kg":0.} for c in CIRCUITS}
    hours=[];refill=spill=0.
    for h in range(6):
        order=sorted(states);order=order[h:]+order[:h]
        eligible=[i for i in order if states[i][h]=="SAMPLED_ELIGIBLE"]
        q=[Request(i,groups[i],10.,2.,5.,.7,k) for k,i in enumerate(eligible)]
        d=dispatch(reservoir,CIRCUITS,q,250.)
        reservoir=replace(reservoir,storage_m3=d["storage_end_m3"]);refill+=d["refill_m3"];spill+=d["spill_m3"]
        for a in d["allocations"]:
            if a["id"] not in eligible or a["circuit"]!=groups[a["id"]]:raise ArithmeticError("assignment")
            for key in by[a["circuit"]]:by[a["circuit"]][key]+=a[key]
        for c in CIRCUITS:
            rows=[a for a in d["allocations"] if a["circuit"]==c.id]
            if sum(a["flow_m3h"] for a in rows)>c.max_flow_m3h+1e-8 or sum(a["pump_kw"] for a in rows)>c.max_pump_kw+1e-8:raise ArithmeticError("circuit limits")
        hours.append({"lead_h":h,"unknown":sum(states[i][h]=="UNKNOWN" for i in states),"eligible":len(eligible),"dispatch":d})
    total={k:sum(r[k] for r in by.values()) for k in next(iter(by.values()))}
    if abs(initial+refill-spill-total["water_m3"]-reservoir.storage_m3)>1e-8 or abs(total["water_m3"]*1000-total["retained_kg"]-total["loss_kg"])>1e-6:raise ArithmeticError("closure")
    return {"threshold_c":threshold,"wind_limit_ms":wind,"circuits":by,"totals":total,"hours":hours,"storage_end_m3":reservoir.storage_m3}

def replay():
    aid,n,h=PIN;b=download_original(aid)
    if len(b)!=n or sha256(b).hexdigest()!=h:raise ValueError("ZIP identity")
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.testzip() is not None or z.namelist()!=["geo05.json"]:raise ValueError("ZIP CRC")
        r=z.read("geo05.json")
    if sha256(r).hexdigest()!=RECEIPT:raise ValueError("receipt identity")
    d=json.loads(r)
    if d["missing"] or d["operational"] or d["source_fields"]!=41:raise ValueError("source support")
    groups=group(candidates())
    return {"schema":"geo05-two-circuit-fixture/1","assignment":groups,"fixture_only":True,"actual_sector_assignment":None,"actual_production":None,"actual_capacity_verified":False,"operational":False,"parameters":[vars(c) for c in CIRCUITS],"scenarios":[simulate(d["scenarios"],groups,t,w) for t in (-2.,-4.) for w in (6.,10.)]}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    d=replay();a.out.write_text(json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n")
    print(json.dumps([{k:r[k] for k in ("threshold_c","wind_limit_ms","totals","circuits")} for r in d["scenarios"]]))
