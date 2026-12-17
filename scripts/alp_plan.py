#!/usr/bin/env python3
"""RC4-E: bind itinerary km-days to independently reparsed dated declarations."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from alp_dashboard import report_snapshot
from alp_economics import evaluate

NOMINAL={"masella":74,"la-molina":71,"alp2500":145}
DOMAINS={"masella","la-molina","alp2500","font-romeu","les-angles","formigueres",
         "porte-puymorens","grandvalira","pal-arinsal","ordino-arcalis"}


def index(snapshots):
    out={}
    for s in snapshots:
        for r in s["records"]:
            d=r.get("report")
            if r["domain"] not in NOMINAL or r["state"]!="parsed" or not d:
                continue
            retrieved=datetime.fromisoformat(r["retrieved_at"].replace("Z","+00:00"))
            if retrieved.utcoffset() is None:
                raise ValueError("timezone required")
            day=d.get("report_date")
            if retrieved.astimezone(ZoneInfo("Europe/Madrid")).date().isoformat()!=day:
                continue
            km=d.get("km_open_declared")
            if type(km) not in (int,float) or not 0<=km<=NOMINAL[r["domain"]]:
                continue
            out.setdefault((r["domain"],day),[]).append((km,r["raw_sha256"]))
    return out


def plan(spec,snapshots):
    lookup=index(snapshots)
    visits=[]
    evidence=[]
    for v in spec["visits"]:
        d=v["domain"]
        if d not in DOMAINS:
            raise ValueError("unknown domain")
        # Never combine commercial km across interconnected domains.
        rows=lookup.get((d,v["date"]),[])
        values={r[0] for r in rows}
        if len(values)==1:
            km=next(iter(values))
            state="DATED_OPERATOR_DECLARATION"
        else:
            km=None
            state="CONFLICTING_DECLARATIONS" if rows else "UNKNOWN"
        visits.append({**v,"available_km":km,"nominal_km":NOMINAL.get(d),
                       "availability_basis":"operator_snapshot" if km is not None else None})
        evidence.append({"domain":d,"date":v["date"],"state":state,"available_km_declared":km,
                         "source_sha256":sorted({h for _,h in rows})})
    result=evaluate({**spec,"visits":visits})
    return {"schema":"alp-dated-plan/1","result":result,"evidence":evidence,
            "actual_available_km":None,"live_tariffs":False,"entitlement_verified":False,
            "warning":"Historical dated declarations, not observed operations. Unknown future/undated reports never become zero or full terrain. Prices and entitlement are caller assumptions."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,required=True)
    p.add_argument("--reports",type=Path,action="append",default=[])
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=a.input.read_bytes()
    snapshots=[report_snapshot(f) for f in a.reports]
    result=plan(json.loads(raw),snapshots)
    result["input_sha256"]=hashlib.sha256(raw).hexdigest()
    result["report_manifest_sha256"]=[s["manifest_sha256"] for s in snapshots]
    a.out.write_text(json.dumps(result,allow_nan=False,indent=2)+"\n")
    print(json.dumps(result["result"]))


if __name__=="__main__":
    main()
