#!/usr/bin/env python3
"""Frozen WFJ failure forensics; no automatic rescue, parameter fitting or promotion."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from pathlib import Path
import geo_obs_h11_hydraulic_skin as h
import geo_obs_wfj_state_sensitivity as s
from geo_obs_spatial_operator import canonical,sha

ART=17355234232
ZIP="ef234ae64c5b604d98c6123f00189cf91ca0cd0629dc19a0affff722024b0713"
RECEIPT="f65521b2c0e3da92275828637b21dadb83e640a14ddf5559aced949513b6a2ee"

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=96823 or sha(raw)!=ZIP:
        raise ValueError("shadow archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(set(z.namelist()))!=len(z.namelist()):
            raise ValueError("shadow CRC")
        d=json.loads(z.read("wfj-state-ssa-albedo-shadow.json"))
    digest=d.pop("sha256_receipt")
    if digest!=RECEIPT or sha(canonical(d))!=digest:
        raise ValueError("shadow receipt")
    return d

def residuals(layers,met,sw,lw,dt,absorptivity):
    top=layers[0];d=h.diagnose(top)
    g=2*top["conductivity_w_m_k"]/top["depth_m"]
    def ev(ts,wet):
        sensible,_,rate=h.turbulent(met["air_c"],met["dewpoint_c"],met["pressure_hpa"],met["wind_ms"],ts,h.COEFFICIENT)
        di,dl=h.vapor_split(rate*dt,d["ice_kg_m2"],d["liquid_kg_m2"] if wet else 0.)
        rad=absorptivity*sw+.99*(lw-h.SIGMA*(ts+273.15)**4)
        latent=(h.LS*di+h.LV*dl)/dt
        net=rad+sensible+latent
        cond=g*(ts-d["temperature_c"])
        return {"temperature_c":ts,"wet":wet,"residual_w_m2":net-cond,"solid_vapor":di,"liquid_vapor":dl,
                "net_w_m2":net,"cond_w_m2":cond}
    dry=ev(0.,False);wet=ev(0.,d["liquid_kg_m2"]>1e-10);low=ev(-50.,False)
    rd,rw,rl=(x["residual_w_m2"] for x in (dry,wet,low))
    reason="UNCLASSIFIED"
    mix=None
    if rw<0<rd and dry["solid_vapor"]>0 and wet["liquid_vapor"]>0:
        reason="PHASE_SWITCH_DISCONTINUITY"
        f=rd/(rd-rw)
        di=(1-f)*dry["solid_vapor"]+f*wet["solid_vapor"]
        dl=(1-f)*dry["liquid_vapor"]+f*wet["liquid_vapor"]
        mix={"liquid_partition_fraction":f,"solid_vapor":di,"liquid_vapor":dl,
             "residual_w_m2":(1-f)*rd+f*rw,
             "mass_residual":di+dl-dry["solid_vapor"]-dry["liquid_vapor"],
             "enthalpy_identity_j_m2":((1-f)*dry["net_w_m2"]+f*wet["net_w_m2"])*dt+h.LF*dl
                 -(dry["net_w_m2"]*dt+h.LF*dry["liquid_vapor"])}
        if not 0<f<1 or abs(mix["mass_residual"])>1e-10 or abs(mix["enthalpy_identity_j_m2"])>1e-7:
            raise ArithmeticError("mixed boundary identity")
    elif rl<0:
        reason="COLD_ROOT_BELOW_DOMAIN"
    elif rd>0:
        reason="ZERO_DRY_RESIDUAL_POSITIVE"
    return {"reason":reason,"top":top,"diagnosed_top":d,"forcing":met,"sw":sw,"lw":lw,
            "dt_seconds":dt,"absorptivity":absorptivity,"dry_zero":dry,"wet_zero":wet,"dry_low":low,
            "mixed_boundary_candidate":mix}

def run(raw,old):
    head,_,rows=s.observations(raw);idx={t:i for i,(t,_) in enumerate(rows)}
    alt=float(head["altitude"].split(";")[0])
    traces=[]
    original=h.skin
    for w in old["windows"]:
        for phase in s.PHASES:
            for case in s.CASES:
                prev=w["cases"][str(phase)][case]
                if prev["status"]!="SKIN_ROOT_UNSUPPORTED":
                    continue
                i=idx[s.local_label(w["start_utc"])]
                fails=[]
                def trace(layers,met,sw,lw,dt,*,absorptivity=.2):
                    q=original(layers,met,sw,lw,dt,absorptivity=absorptivity)
                    if q is None:
                        fails.append(residuals(layers,met,sw,lw,dt,absorptivity))
                    return q
                # Scoped instrumentation of both call sites; restoration even on error.
                h.skin=trace;s.skin=trace
                try:
                    result=s.replay(rows[i:i+7],alt,phase,case,w["prior_alpha"])
                finally:
                    h.skin=original;s.skin=original
                if result!=prev or not fails:
                    raise ValueError("failed path does not reproduce original")
                traces.append({"window_start_utc":w["start_utc"],"case":case,"phase":phase,
                               "completed_intervals":result["completed_intervals"],"rejections":fails})
    if len(traces)!=6:
        raise ValueError("unexpected frozen failures")
    return {"schema":"geo-obs-wfj-skin-failure-audit/0.1","shadow_archive_sha256":ZIP,
            "shadow_receipt_sha256":RECEIPT,"source_sha256":sha(raw),"traces":traces,
            "limitations":["Candidate mixed boundary is a local conservation identity, not a validated new solver.",
                           "No changes to H11 defaults; no rescued trajectories counted as skill."],
            "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert h.LS-h.LV==h.LF
    # Algebraic phase-switch witness: residual signs straddle zero, same total vapor.
    a,b=1.,-2.;f=a/(a-b)
    assert 0<f<1 and abs((1-f)*a+f*b)<1e-12

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path);p.add_argument("--archive")
    p.add_argument("--shadow");p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test();return
    if not a.out:p.error("--out required")
    d=run(s.source(a.archive),frozen(a.shadow));d["sha256_receipt"]=sha(canonical(d))
    with a.out.open("x") as f:json.dump(d,f,allow_nan=False);f.write("\n")
    for x in d["traces"]:print("WFJ skin rejection",x["window_start_utc"],x["case"],x["phase"],x["rejections"])
    print("WFJ skin audit receipt",d["sha256_receipt"])
if __name__=="__main__":main()
