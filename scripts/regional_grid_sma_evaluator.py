#!/usr/bin/env python3
"""Replay SMA campaign against the immutable ICON-EU verification plan.

Readiness only until independently documented observation QC and measurement
representativeness exist. Scoring functions can be tested without admitting data.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import sys
import regional_grid_sma_bulletin as campaign

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from ledger_a1_probabilistic import crps, probability, brier

PLAN_SHA="1171b152c51ec2a4ea4acf66ed0d60c6c3059dd1de0ed14462416ed14bca617d"
THRESHOLDS=(1,5,10,20)
UTC=dt.timezone.utc

def sha(b):return hashlib.sha256(b).hexdigest()
def identity(r):return sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
def stamp(s):
    t=dt.datetime.fromisoformat(s)
    if t.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    return t

def metric_row(members,observed):
    if len(members)!=40 or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in [*members,observed]):
        raise ValueError("invalid complete snowfall sample")
    s=sorted(members)
    def q(p):
        i=(len(s)-1)*p
        return s[math.floor(i)]+(s[math.ceil(i)]-s[math.floor(i)])*(i%1)
    err=q(.5)-observed
    return {"CRPS":crps(s,observed),"absolute_error":abs(err),"squared_error":err**2,
            "signed_error":err,"covered_p10_p90":q(.1)<=observed<=q(.9),
            "Brier":{str(t):brier(probability(s,t),observed>=t) for t in THRESHOLDS}}

def readiness(plan,observations,captured,as_of):
    if plan["schema"]!="regional-sma-verification-plan/1" or len(plan["candidates"])!=6:
        raise ValueError("invalid plan")
    if captured>as_of:raise ValueError("future capture")
    ix={}
    for o in observations:
        k=(o["station_label"],o["valid_from"],o["valid_to"])
        if k in ix:raise ValueError("duplicate observation window")
        if stamp(o["valid_to"])>captured or stamp(o["captured_at"])!=captured:
            raise ValueError("invalid observation availability")
        ix[k]=o
    rows=[]
    for c in plan["candidates"]:
        r=dict(c);h=r.pop("candidate_sha256")
        if identity(r)!=h or len(r["members"])!=40:raise ValueError("candidate identity")
        a,b=stamp(r["valid_from"]),stamp(r["valid_to"])
        if not stamp(plan["registered_at"])<a or b-a!=dt.timedelta(days=1):
            raise ValueError("not a prospective 24h window")
        o=ix.get((r["station_label"],r["valid_from"],r["valid_to"]))
        state=("NOT_MATURE" if as_of<b else "MATURE_NO_OBSERVATION" if o is None
               else "OBSERVATION_PRESENT_ADMISSION_BLOCKED")
        rows.append({"station_id":r["station_id"],"label":r["station_label"],"valid_to":r["valid_to"],
                     "candidate_sha256":h,"state":state,
                     "observed_cm":o["value"] if o else None,
                     "blockers":["MEASUREMENT_METHOD","DOCUMENTED_QC","STATION_REPRESENTATIVENESS"] if o else [],
                     "scores":None})
    return rows

def run(plan_dir,source,out):
    pr=(plan_dir/"manifest.json").read_bytes()
    if sha(pr)!=PLAN_SHA:raise ValueError("preregistered plan digest mismatch")
    p=json.loads(pr)
    sr=(source/"manifest.json").read_bytes();s=json.loads(sr)
    if s["schema"]!="regional-sma-campaign/1" or s["state"]!="RAW_OBSERVATION_CANDIDATES":
        raise ValueError("invalid campaign capture")
    if s["file"]!="estatneu.html":raise ValueError("unexpected source filename")
    raw=(source/s["file"]).read_bytes()
    if sha(raw)!=s["source_sha256"]:raise ValueError("bulletin digest mismatch")
    captured=stamp(s["retrieved_utc"])
    result=campaign.extract(raw,captured)
    if result["observations"]!=s["observations"]:raise ValueError("observation replay mismatch")
    now=dt.datetime.now(UTC)
    rows=readiness(p,result["observations"],captured,now)
    report={"schema":"regional-sma-evaluator-readiness/1","as_of":now.isoformat(),
            "plan_sha256":sha(pr),"campaign_manifest_sha256":sha(sr),"bulletin_sha256":sha(raw),
            "candidates":rows,"not_mature":sum(r["state"]=="NOT_MATURE" for r in rows),
            "observations_present":sum(r["observed_cm"] is not None for r in rows),
            "admitted":0,"scores":None,"calibrated":False,"skill_verified":False}
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(report,ensure_ascii=False,allow_nan=False)+"\n")
    print(json.dumps(report,ensure_ascii=False,allow_nan=False))
def selftest():
    r=metric_row([5.]*40,5.)
    assert r["CRPS"]==0 and r["absolute_error"]==0 and r["covered_p10_p90"]
    assert all(v==0 for v in r["Brier"].values())
    r=metric_row([0.]*20+[10.]*20,5.)
    assert r["CRPS"]==2.5 and r["signed_error"]==0 and r["Brier"]["5"]==.25
    r=metric_row([10.]*40,5.)
    assert r["signed_error"]==5 and r["squared_error"]==25 and not r["covered_p10_p90"]
    try:metric_row([0.]*39,0.)
    except ValueError:pass
    else:raise AssertionError("partial roster accepted")
    print("SMA evaluator metric selftest OK")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",type=Path,default=Path("plan"))
    p.add_argument("--source",type=Path,default=Path("campaign"))
    p.add_argument("--out",type=Path,default=Path("regional-sma-evaluation"))
    p.add_argument("--selftest",action="store_true");a=p.parse_args()
    if a.selftest:selftest()
    else:run(a.plan,a.source,a.out)
