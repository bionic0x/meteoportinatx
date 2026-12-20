#!/usr/bin/env python3
"""Frozen #592 near-saturation sensitivity; never replace the source RH."""
import argparse
import io
import json
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
import geo_obs_wfj_spring_conditional as p
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_march_radiation_instruments as r
from geo_obs_spatial_operator import canonical,sha

ART=17366710271
ZIP="bf53fd1540d6739a0cf6f224169ea7c0f613ea5a502b8f5542afabcf98ad113b"
PIN="63c231ed40f5e34ffaba0f73a32f0d53626ea4b1f7b3f65c4ec833bc4e997222"
# Narrow retrospective sensitivity for 100.1/100.2% labels, not inferred
# sensor calibration or a general QC relaxation.
UPPER=1.002
TARGETS=(1.,.999)
REFERENCE="WMO measurement uncertainty discussion: Evolution and Accuracy of Surface Humidity Reports, JTECH 2013, doi:10.1175/JTECH-D-12-00232.1. Not a WFJ sensor-specific calibration."

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=29280 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-spring-conditional-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def shadow_rh(seq,target):
    if target not in TARGETS:raise ValueError("hypothesis")
    result=[];audit=[]
    for t,v in seq:
        q=dict(v);rh=v["RH"]
        if rh is not None and 1.<rh<=UPPER:
            q["RH"]=target
            audit.append({"utc":s.utc(t),"raw_rh":rh,"shadow_rh":target,
                          "raw_ta_k":v["TA"],"delta_percentage_points":100*(target-rh)})
        result.append((t,q))
    return result,audit

def run(previous,raw,files):
    _,_,rows=s.observations(raw);result=[]
    for q in previous["profiles"]:
        if q["date"] not in ("20170328","20170404"):continue
        state=q["states"][0]
        if sha(files[q["member"]])!=state["sha256"]:raise ValueError("profile identity")
        start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
        left=max(t for t,_ in rows if t<=start);right=min(t for t,_ in rows if t>=end)
        seq=[(t,v) for t,v in rows if left<=t<=right]
        if len(seq)!=49 or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):raise ValueError("support")
        night,_,_=r.night_possible(seq);runs=[];audits=[]
        for target in TARGETS:
            seq2,audit=shadow_rh(night,target);audits.extend(audit)
            if not audit:raise ValueError("expected RH sensitivity labels")
            for phase in ((1.,0.) if any(v["PSUM"]>0 for _,v in seq) else (1.,)):
                old=next(x for x in q["runs"] if x["state"]==0 and x["mode"]=="GRAVITY" and x["phase_snow_fraction"]==phase)
                new=p.replay(seq2,start,state["layers"],"GRAVITY",phase,30.)
                if new["points"][:len(old["points"])]!=old["points"]:
                    raise ArithmeticError("frozen accepted prefix changed")
                runs.append({"rh_hypothesis":target,"phase_snow_fraction":phase,
                    "exact_prior_accepted_labels":len(old["points"]),"strict_status":old["status"],**new})
                print("WFJ RH shadow",q["date"],target,phase,{k:v for k,v in new.items() if k!="points"},flush=True)
        result.append({"date":q["date"],"raw_rh_changes":audits,"runs":runs,
                       "original_positive_labels":q["raw_positive_labels"]})
    return {"schema":"geo-obs-wfj-spring-rh-sensitivity/0.1","previous_receipt":PIN,
        "source_sha256":sha(raw),"reference":REFERENCE,"upper_bound":UPPER,"profiles":result,
        "limitations":["Only 1<RH<=1.002 altered in copied forcing; values beyond bound still rejected. Two hypothetical target values, no station calibration or proof of absent supersaturation.",
                       "All other source variables unchanged; frozen -4W/m2 radiation shadow retained. Existing accepted strict prefix required exact.",
                       "H11 gravity only, observed PSUM end-label and phase scenarios conditional; no certified LYSI timing or new operational acceptance."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    t=datetime(2017,4,4,11);v={"RH":1.001,"TA":273.15}
    q,a=shadow_rh([(t,v),(t+timedelta(minutes=30),{"RH":1.003,"TA":273.15})],1.)
    assert q[0][1]["RH"]==1. and q[1][1]["RH"]==1.003 and v["RH"]==1.001 and len(a)==1

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--previous")
    parser.add_argument("--archive");parser.add_argument("--instruments");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    _,files=s.original(a.instruments);out=run(frozen(a.previous),s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ RH receipt",out["sha256_receipt"])
if __name__=="__main__":main()
