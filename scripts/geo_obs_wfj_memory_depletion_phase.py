#!/usr/bin/env python3
"""Frozen depletion diagnosis, conservative adaptive remesh and precipitation phase sensitivity.
No measured phase or structural channel connectivity inferred from the model."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
import geo_obs_wfj_continuous_memory as m
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
import geo_obs_wfj_sno_geometry_ground as g
import geo_obs_wfj_dual_domain_march as d
import geo_obs_h11_hydraulic_skin as h
import alp_h11_layer_enthalpy as ent
from geo_obs_spatial_operator import canonical,sha

ART=17367821653
ZIP="c233b13186b05287e5109d3c447f36906ff2551385dc12ffbfadea15512b36da"
PIN="8a29083e977e9c1fe1998680f65275604cf998b096411f13a5f1c656e7eec891"
END=datetime(2017,4,8,18)
REFERENCE="Jennings et al. 2018 doi:10.1038/s41467-018-03629-7; Sims and Liu 2015 doi:10.1175/JHM-D-14-0211.1; adaptive mesh precedent The Cryosphere 15,1065,2021. No published fitted coefficients imported."

def frozen(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=33347 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-continuous-memory-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def audit_failure(old,rows):
    q=old["result"]["continuous"];rejection=q["rejection"]
    ta=datetime.fromisoformat(rejection["left"]);tb=ta+s.STEP
    seq,_=m.forcing(rows,ta,tb,1.);a,b=seq[0][1],seq[1][1]
    cols=[g.merge_top(col)[0] for col in q["last_columns"]]
    dt=min(1800-rejection["local_seconds"],e.MAX_THERMAL_DT,.8*min(h.geometry(col)[2] for col in cols))
    fa,fb=n.exact_forcing(a,2540.),n.exact_forcing(b,2540.)
    w=(rejection["local_seconds"]+dt/2)/1800
    met={k:fa[k]+(fb[k]-fa[k])*w for k in fa}
    sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*w;lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*w
    records=[];original=h.advance
    def trace(layers,**kw):
        ans=original(layers,**kw)
        if ans["status"]=="UNKNOWN_OUTSIDE_PHASE_DOMAIN":
            oldstate,conductance,_=ent.geometry(layers)
            flux=[k*(x["temperature_c"]-y["temperature_c"]) for k,x,y in zip(conductance,oldstate,oldstate[1:])]
            for i,x in enumerate(layers):
                inc=kw["dt_seconds"]*((kw["surface_flux_w_m2"] if i==0 else flux[i-1])+(kw["ground_flux_w_m2"] if i==len(layers)-1 else -flux[i]))
                proposed={**x,"enthalpy_j_m2":x["enthalpy_j_m2"]+inc}
                try:ent.diagnose(proposed)
                except ValueError as exc:records.append({"index":i,"reason":str(exc),"before":x,"proposed":proposed,
                    "enthalpy_increment_j_m2":inc,"ice_exhaustion_energy_j_m2":x["mass_kg_m2"]*h.LF-x["enthalpy_j_m2"]})
        return ans
    h.advance=trace
    try:out=[h.step(col,met,sw,lw,0.,0.,dt,routing=e.no_route) for col in cols]
    finally:h.advance=original
    if [x["status"] for x in out]!=rejection["domain_status"] or not records:raise ArithmeticError("frozen rejection not reproduced")
    return {"dt_seconds":dt,"domain_status":[x["status"] for x in out],"offending_cells":records,
        "original_last_state_sha256":sha(canonical(q["last_columns"]))}

def remesh_factory(ice_limit):
    def remesh(layers):
        out,events=g.merge_top(layers)
        while len(out)>1:
            a,b=out[:2];v=ent.diagnose(a)
            if v["ice_kg_m2"]>ice_limit or v["ice_kg_m2"]/a["mass_kg_m2"]>.1:break
            depth=a["depth_m"]+b["depth_m"]
            q={"depth_m":depth,"mass_kg_m2":a["mass_kg_m2"]+b["mass_kg_m2"],"enthalpy_j_m2":a["enthalpy_j_m2"]+b["enthalpy_j_m2"],
               "conductivity_w_m_k":depth/(a["depth_m"]/a["conductivity_w_m_k"]+b["depth_m"]/b["conductivity_w_m_k"])}
            ent.geometry([q,*out[2:]])
            before=h.totals(out);new=[q,*out[2:]];after=h.totals(new)
            if abs(before[0]-after[0])>1e-10 or abs(before[1]-after[1])>1e-7:raise ArithmeticError("depletion merge closure")
            events.append({"kind":"LOW_SOLID_SURFACE_MERGE","old_top_depth_m":a["depth_m"],"neighbor_depth_m":b["depth_m"],
                           "old_top_ice_mm":v["ice_kg_m2"],"merged":q})
            out=new
        return out,events
    return remesh

def saturation(t):
    return 6.112*math.exp(17.62*t/(243.12+t))

def wet_bulb(ta,td,pressure):
    if not -50<=td<=ta<=40 or not 500<=pressure<=1100:raise ValueError("wet bulb domain")
    e0=saturation(td);lo=td;hi=ta
    for _ in range(55):
        mid=(lo+hi)/2
        value=saturation(mid)-.00066*(1+.00115*mid)*pressure*(ta-mid)-e0
        if value<0:lo=mid
        else:hi=mid
    return (lo+hi)/2

def phase_schedule(seq,center,width):
    result={};audit=[]
    for (_,a),(tb,b) in zip(seq,seq[1:]):
        if b["PSUM"] is None or b["PSUM"]<=0:continue
        if not s.valid(a) or not s.valid(b):
            audit.append({"utc":s.utc(tb),"raw_psum_mm":b["PSUM"],"status":"UNKNOWN_FORCING"});continue
        fa,fb=n.exact_forcing(a,2540.),n.exact_forcing(b,2540.)
        x={k:(fa[k]+fb[k])/2 for k in fa};tw=wet_bulb(x["air_c"],x["dewpoint_c"],x["pressure_hpa"])
        prob=1/(1+math.exp((tw-center)/width))
        result[s.utc(tb)]=prob
        audit.append({"utc":s.utc(tb),"raw_psum_mm":b["PSUM"],"wet_bulb_c":tw,"p_snow_hypothesis":prob,
                      "expected_snow_mm":prob*b["PSUM"],"expected_rain_mm":(1-prob)*b["PSUM"]})
    return result,audit

def execute(seq,start,end,layers,label,*,ice_limit=None,schedule=None,checkpoint=None):
    params=d.CASES["PREFERENTIAL_ISOLATED"]
    cfg={"case":"LATERAL","depletion_ice_limit_mm":ice_limit,"phase_schedule":None if schedule is None else sha(canonical(schedule))}
    out=e.replay(seq,start,layers,params,label,hydraulic_step=p.router(True,None,1.,[]),diagnostic_fn=p.endpoint,
        remesh_fn=None if ice_limit is None else remesh_factory(ice_limit),
        duration_seconds=(end-start).total_seconds(),checkpoint=checkpoint,checkpoint_context=sha(canonical(cfg)),
        hydraulic_budget=950000,precipitation_phase_schedule=schedule)
    print("WFJ depletion/phase",label,{k:v for k,v in out.items() if k not in ("points","last_columns","remesh_events","checkpoint")},flush=True)
    return out

def exact_restart(seq,layers):
    start=m.START;split=start+timedelta(hours=12);end=start+timedelta(hours=24)
    full=execute([(t,v) for t,v in seq if t<=end],start,end,layers,"PREFIX_CONTINUOUS")
    first=execute([(t,v) for t,v in seq if t<=split],start,split,layers,"PREFIX_FIRST")
    if first["checkpoint"] is None:return {"status":"UNKNOWN_FIRST","runs":[full,first]}
    second=execute([(t,v) for t,v in seq if split<=t<=end],split,end,layers,"PREFIX_SECOND",checkpoint=first["checkpoint"])
    if full["checkpoint"] is None or second["checkpoint"] is None:return {"status":"UNKNOWN_COMPLETION","runs":[full,first,second]}
    delta=abs(sum(full["runoff_mm_by_domain"])-sum(first["runoff_mm_by_domain"])-sum(second["runoff_mm_by_domain"]))
    if full["checkpoint"]!=second["checkpoint"] or delta>1e-8:raise ArithmeticError("restart equality")
    # Verify tampered checkpoint and altered numerical context are rejected.
    bad=dict(first["checkpoint"]);bad["sha256_state"]="0"*64
    try:execute([(t,v) for t,v in seq if split<=t<=end],split,end,layers,"TAMPERED",checkpoint=bad)
    except ValueError as ex:
        if "restart identity" not in str(ex):raise
    else:raise ArithmeticError("tampered checkpoint accepted")
    return {"status":"EXACT_24H_RESTART_PASS","runoff_difference_mm":delta,"checkpoint_sha256":full["checkpoint"]["sha256_state"],"runs":[full,first,second]}

def channel_diagnostic(points):
    out=[]
    for a,b in zip(points,points[1:]):
        x,y=a["extra"][1],b["extra"][1]
        l0,l1=x["liquid_mm_domain"],y["liquid_mm_domain"]
        c0,c1=x["lower_half_m_cold_content_j_m2_domain"],y["lower_half_m_cold_content_j_m2_domain"]
        if l0>1e-6 and l1<=1e-6 or c0<=1e-6 and c1>1e-6:
            out.append({"utc":b["utc"],"liquid_before_mm_domain":l0,"liquid_after_mm_domain":l1,
                        "lower_cold_before_j_m2_domain":c0,"lower_cold_after_j_m2_domain":c1,
                        "interpretation":"Loss of liquid or renewed basal cold content; not measured closure of a structural channel"})
    return out

def run(experiment,old,profiles,raw,files):
    _,_,rows=s.observations(raw);profile=next(x for x in profiles["profiles"] if x["date"]=="20170328")["states"][0]
    layers=profile["layers"];seq,audit=m.forcing(rows,m.START,END,1.)
    failure=audit_failure(old,rows)
    if experiment=="prefix":
        result=exact_restart(seq,layers)
    elif experiment=="depletion":
        result={"runs":[execute([(t,v) for t,v in seq if t<=m.END],m.START,m.END,layers,"REMesh_"+str(z),ice_limit=z) for z in (.01,.05)]}
        for q in result["runs"]:
            q["channel_proxy_events"]=channel_diagnostic(q["points"])
    else:
        schedule,phase_audit=phase_schedule(seq,.5,.5)
        schedules=[{"center_c":c,"width_c":w,"audit":phase_schedule(seq,c,w)[1]} for c,w in ((0.,.5),(.5,.5),(1.,.5))]
        # Two-day segments with identical full schedule hash. Never assimilate a subsequent CAAML.
        runs=[];state=None;start=m.START
        while start<END:
            end=min(start+timedelta(days=2),END)
            q=execute(m.bracket(seq,start,end),start,end,layers,"CHAIN_"+start.isoformat(),ice_limit=.01,schedule=schedule,checkpoint=state)
            runs.append(q)
            if q["checkpoint"] is None:break
            state=q["checkpoint"];start=end
        result={"runs":runs,"phase_audit":phase_audit,"phase_sensitivity":schedules,
                "complete_to_april8":start==END,"channel_proxy_events":[event for q in runs for event in channel_diagnostic(q["points"])],
                "precipitation_applied_mm":math.fsum(q["precipitation_applied_mm"] for q in runs),
                "runoff_mm":math.fsum(sum(q["runoff_mm_by_domain"]) for q in runs)}
    return {"schema":"geo-obs-wfj-memory-depletion-phase/0.1","experiment":experiment,"prior_memory_receipt":PIN,
        "source_sha256":sha(raw),"reference":REFERENCE,"failure_audit":failure,"result":result,
        "forcing_audit":audit,
        "limitations":["Surface low-solid thresholds .01/.05 kg/m2 and ice mass fraction <=.1 are sensitivity hypotheses, not a measured compaction law; merge preserves mass, enthalpy, thickness and series resistance.",
        "Phase uses approximate psychrometric wet bulb at existing reconstructed station pressure. Logistic centers 0/.5/1C width .5C are uncalibrated scenario parameters. Only expected phase mixture at .5C is replayed; probability not measured fraction.",
        "Extended chain uses full schedule fixed before replay and retains all rejections. No subsequent CAAML assimilation. No structural channel state or hydraulic calibration; endpoint proxies only.",
        "No runoff timing or GPR skill, no forecast certification."],"operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert abs(wet_bulb(0.,0.,750.))<1e-10 and -5<wet_bulb(2.,-5.,750.)<2
    x={"depth_m":.01,"mass_kg_m2":.001,"enthalpy_j_m2":.00099*h.LF,"conductivity_w_m_k":.1}
    y={"depth_m":.1,"mass_kg_m2":30.,"enthalpy_j_m2":-10000.,"conductivity_w_m_k":.2}
    q,ev=remesh_factory(.01)([x,y])
    assert len(q)==1 and len(ev)==1 and abs(h.totals(q)[0]-30.001)<1e-10

def main():
    a=argparse.ArgumentParser();a.add_argument("--out",type=Path);a.add_argument("--experiment",choices=("prefix","depletion","chain"));a.add_argument("--previous");a.add_argument("--spring")
    a.add_argument("--archive");a.add_argument("--instruments");a.add_argument("--self-test",action="store_true");args=a.parse_args()
    if args.self_test:self_test();return
    if not args.out or not args.experiment:a.error("--out and --experiment required")
    _,files=s.original(args.instruments)
    out=run(args.experiment,frozen(args.previous),p.frozen(args.spring),s.source(args.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with args.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ depletion receipt",args.experiment,out["sha256_receipt"])
if __name__=="__main__":main()
