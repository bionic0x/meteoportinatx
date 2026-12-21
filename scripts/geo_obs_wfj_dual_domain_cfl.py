#!/usr/bin/env python3
"""CFL-controlled explicit gravity-domain sensitivity; frozen #559 pilot retained."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path
from datetime import datetime, timedelta
from alp_h11_layer_enthalpy import diagnose, WATER_DENSITY
from geo05_snow_density_volume import ICE_DENSITY
from alp_surface_energy import LF
from geo_obs_wfj_dual_domain_march import CASES, step, total, operator
from geo_obs_wfj_positive import source, observations, LOCAL
from geo_obs_spatial_operator import canonical, sha

ART=17360481673
ZIP="9b682ea08062b0a1abda447c338c8084b982de2256fbf1a5a449ccdb8455ff45"
PIN="8167bd496e2985c19a223873e64f85014f81d50cd1e294446804adbbb4d1bde3"
CFL=(.8,.4,.2)
THRESHOLDS=(1e-9,.1,1.)
DURATION=3600.
MACRO=30.
MAX_STEPS=150000
MIN_DT=1e-5

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=32858 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        d=json.loads(z.read("wfj-dual-domain-march-shadow.json"))
    digest=d.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(d))!=PIN:raise ValueError("receipt identity")
    return d

def advective_limit(columns,params):
    """Bound the maximum local derivative of the existing gravity flux law.
    q=K*Se**p; storage per area = mobile pore water volume.
    dq/d(storage) <= p*K/mobile pore volume with ice fixed during flux.
    Recompute after each accepted step; no pressure-head or Richards CFL claim.
    """
    _,_,km,kp,rm,rp,rate=params
    limit=math.inf
    for layers,k,r in zip(columns,(km,kp),(rm,rp)):
        if k==0:continue
        p=3. if r>0 else 1.
        for x in layers:
            ice=diagnose(x)["ice_kg_m2"]
            pore=max(0.,x["depth_m"]-ice/ICE_DENSITY)
            residual=min(pore,r*ice/((1-r)*WATER_DENSITY))
            mobile=pore-residual
            if mobile>0:limit=min(limit,mobile/(p*k))
    if rate>0:limit=min(limit,1/rate)
    return limit

def simulate(initial,params,cfl,amount,*,warm=False,duration=DURATION):
    columns=[[dict(x) for x in initial] for _ in range(2)]
    if warm:columns[1]=[{**x,"enthalpy_j_m2":0.} for x in initial]
    areas=(1-params[0],params[0]);pond=[0.,0.]
    m0,e0=total(columns,areas,pond)
    time=0.;steps=0;runoff=[0.,0.];injected=0.;max_courant=0.;smallest=math.inf;largest=0.
    crossing={str(v):None for v in THRESHOLDS};history=[];status="COMPLETE"
    for end in range(int(MACRO),int(duration)+1,int(MACRO)):
        while end-time>1e-9:
            limit=advective_limit(columns,params)
            dt=min(end-time,cfl*limit)
            if cfl*limit<MIN_DT or steps>=MAX_STEPS:
                status="UNKNOWN_STEP_BUDGET_OR_STIFFNESS";break
            old=math.fsum(runoff)
            mass=amount*dt/10800. # unchanged original pulse rate, 1h diagnostic prefix only
            columns,pond,q=step(columns,pond,params,dt,mass)
            injected+=mass;runoff=[a+b for a,b in zip(runoff,q["runoff"])]
            new=math.fsum(runoff)
            for v in THRESHOLDS:
                key=str(v)
                if crossing[key] is None and old<v<=new:
                    crossing[key]=time+dt*(v-old)/(new-old)
            time+=dt;steps+=1
            if math.isfinite(limit):max_courant=max(max_courant,dt/limit)
            smallest=min(smallest,dt);largest=max(largest,dt)
        if status!="COMPLETE":break
        if abs(time-end)>1e-8:raise ArithmeticError("macro alignment")
        time=float(end)
        if end%300==0:
            history.append({"seconds":end,"runoff_mm_by_domain":list(runoff),
                "matrix_front":operator(columns[0],.02),"preferential_front_separate":operator(columns[1],.02),
                "pond_mm":list(pond)})
    m,e=total(columns,areas,pond)
    mr=m-m0-injected+math.fsum(runoff);er=e-e0-LF*(injected-math.fsum(runoff))
    if abs(mr)>1e-8 or abs(er)>1e-5 or max_courant>cfl+1e-12:raise ArithmeticError("CFL/trajectory conservation")
    return {"status":status,"elapsed_seconds":time,"steps":steps,"cfl":cfl,"original_pulse_mm":amount,
        "duration_seconds":duration,"injected_mm":injected,"prewarm_preferential":warm,
        "min_dt_seconds":smallest if steps else None,"max_dt_seconds":largest if steps else None,
        "max_advective_courant":max_courant,"runoff_mm_by_domain":runoff,"crossing_seconds":crossing,
        "initial_mass_mm":m0,"initial_energy_j_m2":e0,"mass_residual":mr,"energy_residual":er,
        "surface_pending_mm":pond,"history":history}

def compare(rows):
    # Predeclared thresholds: compare medium/fine crossings, 30s and 5%
    # (both must pass), with 0.05mm and 2% accumulation tolerance.
    # No convergence claim for missing crossings or insufficient duration.
    out=[]
    for label in sorted({x["case"] for x in rows}):
        rr=sorted([x for x in rows if x["case"]==label],key=lambda x:-x["cfl"])
        a,b=rr[1:]
        qa,qb=math.fsum(a["runoff_mm_by_domain"]),math.fsum(b["runoff_mm_by_domain"])
        checks=[]
        for threshold in (.1,1.):
            x,y=a["crossing_seconds"][str(threshold)],b["crossing_seconds"][str(threshold)]
            diff=None if x is None or y is None else abs(x-y)
            checks.append({"threshold_mm":threshold,"medium_seconds":x,"fine_seconds":y,"difference_seconds":diff,
                "pass":diff is not None and diff<=30 and diff<=.05*y})
        accumulation=abs(qa-qb)<=.05 and abs(qa-qb)<=.02*qb
        admitted=all(x["status"]=="COMPLETE" for x in rr)
        out.append({"case":label,"crossings":checks,"medium_runoff_mm":qa,"fine_runoff_mm":qb,
            "accumulation_pass":accumulation,"status":"CONDITIONAL_TIME_REFINEMENT_PASS" if admitted and accumulation and all(x["pass"] for x in checks) else "UNKNOWN_OR_NOT_CONVERGED"})
    return out

def forcing_inventory(raw,profile):
    # No shifting the 09:45 manual profile to a 30min label. Only report
    # actual enclosing labels and original interval quantities, not sub-bin rain.
    start=datetime.fromisoformat(profile["profile_label"]).astimezone(LOCAL).replace(tzinfo=None)
    _,_,rows=observations(raw)
    end=start+timedelta(days=1)
    left=max(t for t,_ in rows if t<=start);right=min(t for t,_ in rows if t>=end)
    seq=[(t,v) for t,v in rows if left<=t<=right]
    if len(seq)!=50:raise ValueError("source bracket support")
    return {"profile_local":start.isoformat(),"requested_end_local":end.isoformat(),
        "first_label":left.isoformat(),"last_label":right.isoformat(),"records":len(seq),
        "psumm_values":[v["PSUM"] for _,v in seq],"lysi_values":[v["LYSI"] for _,v in seq],
        "negative_iswr_labels":[t.isoformat() for t,v in seq if v["ISWR"] is not None and v["ISWR"]<0],
        "hs_m":[v["HS"] for _,v in seq],"support_status":"OFF_GRID_INITIALIZATION; PSUM/LYSI EDGES UNKNOWN",
        "replay_status":"NOT_RUN; atmospheric coupling to dual domain not yet implemented"}

def run(old,raw):
    p=next(x for x in old["profiles"] if x["member"]==old["selected"])
    initial=p["layers"];rows=[]
    cases=(("ISOLATED_12","PREFERENTIAL_ISOLATED",12.,False),
           ("ISOLATED_36","PREFERENTIAL_ISOLATED",36.,False),
           ("EXCHANGE_36","PREFERENTIAL_EXCHANGE",36.,False),
           ("WARM_36","PREFERENTIAL_ISOLATED",36.,True))
    for label,key,amount,warm in cases:
        for cfl in CFL:
            q={"case":label,**simulate(initial,CASES[key],cfl,amount,warm=warm)}
            print("WFJ CFL", {k:v for k,v in q.items() if k!="history"},flush=True)
            rows.append(q)
    return {"schema":"geo-obs-wfj-dual-domain-cfl/0.1","previous_receipt":PIN,
        "source_sha256":sha(raw),"runs":rows,"comparison":compare(rows),"forcing_inventory":forcing_inventory(raw,p),
        "limitations":["Explicit gravity flux derivative bound with frozen ice at each transport stage, recomputed after each substep. Not a general Richards stability proof.",
        "Same pulse rate as #559, 1h prefix only. Crossing thresholds and tolerances declared before execution, no calibration; linear interpolation of cumulative step export.",
        "No atmosphere, energy diffusion, observed travel-time or GPR validation. Lateral and phase-change splitting also require refinement.",
        "Missing crossing or step-budget failure stays UNKNOWN; no automatic promotion."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.01,"mass_kg_m2":2.,"enthalpy_j_m2":0.,"conductivity_w_m_k":.1}
    cols=[[x],[x]];p=CASES["PREFERENTIAL_ISOLATED"]
    expected=(.01-2/ICE_DENSITY)/p[3]
    assert abs(advective_limit(cols,p)-expected)<1e-12
    a=simulate([x,x],p,.4,36.,warm=True,duration=30.)
    assert a["status"]=="COMPLETE" and a["max_advective_courant"]<=.4+1e-12
    assert a["steps"]>1 and abs(a["injected_mm"]-.1)<1e-10

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--previous")
    parser.add_argument("--archive");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    d=run(frozen(a.previous),source(a.archive));d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    print("WFJ CFL comparison",d["comparison"])
    print("WFJ March forcing",d["forcing_inventory"])
    print("WFJ CFL receipt",d["sha256_receipt"])
if __name__=="__main__":main()
