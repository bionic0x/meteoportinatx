"""Aggregate independent frozen WFJ refinement receipts, preserving missing cases."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

CASES = {"AREA_005": (.05,1,30.,.4), "AREA_020": (.2,1,30.,.4),
         "TIME_FINE": (.1,1,15.,.2), "MESH_34": (.1,2,15.,.2), "MESH_51": (.1,3,15.,.2)}
PAIRS = (("FROZEN_LATERAL_17","TIME_FINE"),("TIME_FINE","MESH_34"),("MESH_34","MESH_51"))


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def crossing(run, threshold):
    for point in run["points"]:
        if math.fsum(point["runoff_mm_by_domain"])>=threshold:
            return point["utc"]
    return None


def complete_24h(run):
    elapsed=run.get("elapsed_seconds")
    return (run.get("status")=="COMPLETE" and type(elapsed) in (int,float)
            and math.isfinite(elapsed)
            and math.isclose(elapsed,86400.,rel_tol=0.,abs_tol=1e-6))


def comparison(a,b,runs):
    if a not in runs or b not in runs:
        return {"a":a,"b":b,"status":"UNKNOWN_MISSING_RECEIPT"}
    x,y=runs[a],runs[b]
    if not all(complete_24h(r) for r in (x,y)):
        return {"a":a,"b":b,"status":"UNKNOWN_INCOMPLETE_TRAJECTORY"}
    u,v=(math.fsum(r["runoff_mm_by_domain"]) for r in (x,y))
    crossings=[]
    for threshold in (.1,1.):
        p,q=crossing(x,threshold),crossing(y,threshold)
        delta=abs((datetime.fromisoformat(p)-datetime.fromisoformat(q)).total_seconds()) if p and q else None
        crossings.append({"threshold_mm":threshold,"native_label_a":p,"native_label_b":q,"difference_seconds":delta})
    ok=abs(u-v)<=.05 and abs(u-v)<=.02*v and all(c["difference_seconds"] is not None and c["difference_seconds"]<=1800 for c in crossings)
    return {"a":a,"b":b,"runoff_mm":[u,v],"difference_mm":abs(u-v),"crossings":crossings,
            "status":"CONDITIONAL_NATIVE_LABEL_REFINEMENT_PASS" if ok else "NOT_CONVERGED_OR_THRESHOLD_UNOBSERVED"}


def aggregate(root):
    runs={};pins={};identity=None
    for label,config in CASES.items():
        name="sensitivity-"+label.lower()
        path=root/("wfj-continuous-"+name+"-shadow.json")
        if not path.is_file():
            continue
        row=json.loads(path.read_text(encoding="utf-8"))
        pin=row.pop("sha256_receipt")
        if digest(row)!=pin or row["schema"]!="geo-obs-wfj-continuous-hydraulic-memory/0.1" or row["experiment"]!=name or any(row[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
            raise ValueError("receipt integrity or scope")
        r=row["result"]
        base,case=r["runs"]
        if r["scenario"]!=label or case["policy"]!=label or tuple(case[k] for k in ("fraction","mesh_factor","dt_max","cfl"))!=config or base["policy"]!="FROZEN_LATERAL_17":
            raise ValueError("scenario identity")
        common=digest({"source":row["source_sha256"],"prior":row["prior_preferential_receipt"],"spring":row["prior_spring_receipt"],"forcing":r["forcing_audit"],"base":base})
        if identity is not None and common!=identity:
            raise ValueError("common support mismatch")
        identity=common
        runs[base["policy"]]=base;runs[label]=case;pins[label]=pin
    checks=[comparison(a,b,runs) for a,b in PAIRS]
    result={"schema":"wfj-refinement-aggregate/1","receipt_pins":pins,"common_support_sha256":identity,
            "missing_scenarios":[k for k in CASES if k not in pins],
            "scenario_status":{k:r["status"] for k,r in runs.items()},
            "refinement":checks,
            "conditional_refinement_pass":len(pins)==len(CASES) and all(c["status"]=="CONDITIONAL_NATIVE_LABEL_REFINEMENT_PASS" for c in checks),
            "operational":False,"physical_validation":False,"ledger_eligible":False}
    result["sha256_receipt"]=digest(result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=aggregate(a.root)
    with a.out.open("x",encoding="utf-8") as f:json.dump(result,f,allow_nan=False,sort_keys=True);f.write("\n")
    print(json.dumps(result,sort_keys=True,allow_nan=False))
