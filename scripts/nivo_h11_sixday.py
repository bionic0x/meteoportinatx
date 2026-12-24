"""WFJ 144 h conditional H11 replay; exact pinned original bytes, explicit QC and failures."""
import argparse
import json
import math
from datetime import timedelta
from pathlib import Path
import geo_obs_wfj_sno_initializer as h
from geo_obs_wfj_positive import source, observations, STEP, utc, forcing, metric
from geo_obs_wfj_sno_nocturnal_shadow import sun
from geo_obs_wfj_state_sensitivity import valid
from geo_obs_h11_hydraulic_skin import step, skin
from geo_obs_h11_mass_exchange import totals
from alp_h11_layer_enthalpy import diagnose, geometry

def prepare(seq):
    out=[]
    audit=[]
    for t,raw in seq:
        v=dict(raw)
        sw,osw=v["ISWR"],v["OSWR"]
        if sw is not None and -4<=sw<0 and osw is not None and -4<=osw<=4 and sun(t)<0:
            v["ISWR"]=0.
            audit.append({"utc":utc(t),"field":"ISWR","raw":sw,"raw_oswr":osw,"derived":0.,"solar":sun(t),"policy":"below_horizon_both_channels_within_4_Wm2"})
        if v["RH"] is not None and 1<v["RH"]<=1.005:
            audit.append({"utc":utc(t),"field":"RH","raw":v["RH"],"derived":1.})
            v["RH"]=1.
        if not valid(v):
            raise ValueError("unadmitted forcing at "+utc(t))
        if v["PSUM"]>0 and v["TA"]>273.15:
            raise ValueError("all-snow phase scenario not admissible")
        out.append((t,v))
    return out,audit

def alpha(v, policy):
    sw,osw=v["ISWR"],v["OSWR"]
    if policy=="observed_sw" and sw>=50 and osw is not None and 0<=osw<=sw:
        return osw/sw
    return .8

def saturated_roundoff(met):
    """Correct binary floating point overshoot only, not physical supersaturation."""
    if met["dewpoint_c"]>met["air_c"]:
        if met["dewpoint_c"]-met["air_c"]>1e-10:
            raise ValueError("dewpoint exceeds air temperature beyond roundoff")
        met={**met,"dewpoint_c":met["air_c"]}
    return met

def replay(seq, initial, policy, ground_flux):
    layers=[dict(l) for l in initial]
    m0,e0=totals(layers)
    external=[]; flux=[]; runoff=[]; points=[]; snapshots={}
    status="COMPLETE"; elapsed=0.; steps=0; smallest=30.
    for (_,a),(end,b) in zip(seq,seq[1:]):
        fa,fb=saturated_roundoff(forcing(a,2540.)),saturated_roundoff(forcing(b,2540.))
        off=0.
        while off<1800-1e-8:
            _,_,lim=geometry(layers)
            dt=min(30.,1800-off,lim*.9)
            if dt<.25 or steps>=150000:
                status="STEP_BUDGET_OR_STABILITY_LIMIT";break
            f=(off+dt/2)/1800
            met=saturated_roundoff({k:fa[k]+(fb[k]-fa[k])*f for k in fa})
            sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
            lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
            # Interpolate reflected flux, not an unweighted albedo average.
            rs=alpha(a,policy)*a["ISWR"]*(1-f)+alpha(b,policy)*b["ISWR"]*f
            absorb=1-rs/sw if sw>0 else .2
            q=step(layers,met,sw,lw,b["PSUM"]*dt/1800,0.,dt,
                   absorptivity=min(1.,max(0.,absorb)),ground_flux_w_m2=ground_flux)
            if q["status"]!="COMPLETE":
                status=q["status"];break
            layers=q["layers"];off+=dt;elapsed+=dt;steps+=1;smallest=min(smallest,dt)
            external.append(q["external_j_m2"])
            flux.append(q["snow"]+q["vapor"]-q["runoff"])
            runoff.append(q["runoff"])
        if status!="COMPLETE":break
        sk=skin(layers,fb,b["ISWR"],b["ILWR"],min(30.,smallest),absorptivity=1-alpha(b,policy))
        points.append({"utc":utc(end),"skin_c":sk["skin_c"] if sk else None,
                       "observed_tss_c":None if b["TSS"] is None else b["TSS"]-273.15,
                       "swe_mm":totals(layers)[0],"observed_swe_mm":b["SWE_M"],
                       "hs_m":math.fsum(l["depth_m"] for l in layers),
                       "observed_hs_m":b["HS"],"lysi_label":b["LYSI"],
                       "runoff_cumulative_mm":math.fsum(runoff)})
        if len(points) in (6,48,144,287,288):
            snapshots[str(len(points)/2)]={"layers":layers,"diagnostics":[diagnose(l) for l in layers]}
    m,e=totals(layers);mr=m-m0-math.fsum(flux);er=e-e0-math.fsum(external)
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("trajectory conservation")
    metrics={}
    for hours in (3,24,72,144):
        p=points[:2*hours]
        pairs=[(x["skin_c"],x["observed_tss_c"]) for x in p if x["skin_c"] is not None and x["observed_tss_c"] is not None]
        metrics[str(hours)]={"planned":2*hours,"paired":len(pairs),"complete":len(p)==2*hours,
            "tss":metric(pairs),"persistence":metric([(seq[0][1]["TSS"]-273.15,o) for _,o in pairs])}
    return {"policy":policy,"ground_flux_w_m2":ground_flux,"status":status,"elapsed_seconds":elapsed,
            "steps":steps,"minimum_dt_seconds":smallest,"mass_residual":mr,"energy_residual":er,
            "metrics":metrics,"points":points,"profiles":snapshots}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--archive",required=True);p.add_argument("--profile",required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    raw=source(a.archive);_,files=h.original(a.profile);h.verified(a.profile)
    initial,_,info=h.parse_sno(files[h.SNO])
    _,_,rows=observations(raw)
    seq=[(t,v) for t,v in rows if h.START<=t<=h.START+timedelta(hours=144)]
    if len(seq)!=289 or any(b[0]-a[0]!=STEP for a,b in zip(seq,seq[1:])):
        raise ValueError("native 144h support")
    seq,audit=prepare(seq)
    runs=[]
    for policy,ground in (("fixed08",0.),("observed_sw",0.)):
        try:
            runs.append(replay(seq,initial,policy,ground))
        except Exception as e:
            runs.append({"policy":policy,"ground_flux_w_m2":ground,"status":"UNKNOWN","error_type":type(e).__name__,"reason":str(e)[:250]})
    report={"schema":"nivo-h11-sixday/1","initial_state":info,"source_sha256":h.sha(raw),"profile_zip_sha256":h.ZIP,
            "qc":audit,"runs":runs,"scope":"same native 30-min observed forcing, all-snow conditional phase, no target assimilation. Flux .06 is prescribed sensitivity, not soil-interface equivalence. No independent skill.","operational":False,"ledger_eligible":False}
    with a.out.open("x") as f:json.dump(report,f,allow_nan=False);f.write("\n")
    print(json.dumps([{k:v for k,v in x.items() if k not in ("points","profiles")} for x in runs]))

if __name__=="__main__":main()
