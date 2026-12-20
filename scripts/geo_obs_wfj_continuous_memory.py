#!/usr/bin/env python3
"""Frozen WFJ continuous hydraulic memory, refinement, and held-out April replay.
No assimilation of the later manual profile or fitted hydraulic parameters."""
import argparse
import io
import json
import math
import subprocess
import zipfile
from datetime import datetime,timedelta
from pathlib import Path
import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_spring_rh as rh
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_dual_spatial as sp
import geo_obs_wfj_dual_domain_march as d
from alp_h11_layer_enthalpy import diagnose
from geo_obs_spatial_operator import canonical,sha

ART=17367031686
ZIP="cd2140bbd10fbc15db5c6dba9d906106156906f3146d9f8a5af421f8015cb3e7"
PIN="ade0cd86066f825d960204e4ab287da886fc833c060b69026cfdfcdf819290ae"
START=datetime(2017,3,28,8,30)
SPLIT=datetime(2017,3,30,10,30)
END=datetime(2017,3,31,11)
BUDGET=450000

def prior(path=None):
    raw=Path(path).read_bytes() if path else subprocess.run(
        ["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{ART}/zip"],
        check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=59058 or sha(raw)!=ZIP:raise ValueError("archive identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("CRC")
        obj=json.loads(z.read("wfj-spring-preferential-shadow.json"))
    digest=obj.pop("sha256_receipt")
    if digest!=PIN or sha(canonical(obj))!=PIN:raise ValueError("receipt identity")
    return obj

def bracket(rows,start,end):
    left=max(t for t,_ in rows if t<=start);right=min(t for t,_ in rows if t>=end)
    seq=[(t,v) for t,v in rows if left<=t<=right]
    if len(seq)<2 or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):raise ValueError("native bracket")
    return seq

def forcing(rows,start,end,target=None):
    seq=bracket(rows,start,end)
    shadow,a,b=r.night_possible(seq)
    if target is not None:shadow,c=rh.shadow_rh(shadow,target)
    else:c=[]
    return shadow,{"night_original_policy":a,"night_possible_policy":b,"rh_copy":c,
        "raw_psum_labels_mm":[{"utc":s.utc(t),"value":v["PSUM"]} for t,v in seq],
        "raw_positive_lysi":[{"utc":s.utc(t),"raw_lysi":v["LYSI"]} for t,v in seq if start<t<=end and v["LYSI"] is not None and v["LYSI"]>0]}

def execute(seq,start,end,layers,label,*,fraction=.1,mesh=1,dt=30.,cfl=.4,phase=None,checkpoint=None,case="LATERAL",phase_boundary_remesh=False):
    params=list(d.CASES["PREFERENTIAL_ISOLATED"]);params[0]=fraction;params=tuple(params)
    cfg={"case":case,"mesh_factor":mesh,"phase":phase,"overlap_rate_s":p.RATE,"source":"frozen WFJ_MOD v7"}
    if phase_boundary_remesh:cfg["phase_boundary_remesh"]="SURFACE_ICE_DEPLETION_COARSENING_V1"
    context=sha(canonical(cfg))
    out=e.replay(seq,start,sp.refine(layers,mesh),params,label,
        hydraulic_step=p.router(True,None,1.,[]),diagnostic_fn=p.endpoint,
        duration_seconds=(end-start).total_seconds(),checkpoint=checkpoint,checkpoint_context=context,
        thermal_dt=dt,hydraulic_cfl=cfl,hydraulic_budget=BUDGET,precipitation_snow_fraction=phase,rejection_diagnostics=True,phase_boundary_remesh=phase_boundary_remesh)
    out.update({"fraction":fraction,"mesh_factor":mesh,"dt_max":dt,"cfl":cfl,"phase":phase,
        "initial_layer_count":len(layers)*mesh,"start_utc":s.utc(start),"end_requested_utc":s.utc(end)})
    print("WFJ memory",label,{k:v for k,v in out.items() if k not in ("points","last_columns","remesh_events","checkpoint")},flush=True)
    return out

def crossing(run,threshold):
    # First native endpoint >= threshold, not an interpolated physical arrival.
    for q in run["points"]:
        if math.fsum(q["runoff_mm_by_domain"])>=threshold:return q["utc"]
    return None

def common_tss(runs):
    maps=[{v["utc"]:v for v in x["points"] if v["radiance_equivalent_skin_c"] is not None and v["observed_tss_c"] is not None} for x in runs]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    return {"labels":common,"scores":{x["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for x,m in zip(runs,maps)}}

def instruments(runs,files,rows):
    th=r.instrument_series(files,"data/SnowTemperature/Tsnow_WFJ_20170301-20170415.txt",6)
    gp=r.instrument_series(files,"data/WaterFront/WaterFrontHeight_WFJ_20170304-20170408.txt",1)
    idx=dict(rows);maps=[{q["utc"]:q for q in x["points"]} for x in runs]
    common=sorted(set.intersection(*(set(m) for m in maps)))
    out=[]
    for shift in (-60,0,60):
        levels=[];gpr=[];lysi=[]
        for i,height in enumerate((.2,.4,.6,.8,1.),1):
            pairs=[]
            for utc in common:
                t=datetime.fromisoformat(utc).astimezone(s.LOCAL).replace(tzinfo=None)+timedelta(minutes=shift)
                if t in th and math.isfinite(th[t][i]) and all(m[utc]["matrix_internal_c_by_height_m"].get(str(height)) is not None for m in maps):
                    pairs.append((utc,th[t][i]))
            levels.append({"height_above_ground_m":height,"pairs":len(pairs),
                "scores":{x["policy"]:s.metric([(m[t]["matrix_internal_c_by_height_m"][str(height)],v) for t,v in pairs]) for x,m in zip(runs,maps)}})
        for u in common:
            t=datetime.fromisoformat(u).astimezone(s.LOCAL).replace(tzinfo=None);label=t+timedelta(minutes=shift)
            if label in gp and math.isfinite(gp[label][0]):
                gpr.append({"utc":u,"nominal_label":label.isoformat(),"raw_height_m":gp[label][0]/100,
                    "matrix_front":{x["policy"]:m[u]["matrix_front"] for x,m in zip(runs,maps)}})
            if t in idx and idx[t]["LYSI"] is not None and idx[t]["LYSI"]>0:
                lysi.append({"utc":u,"raw_lysi_mm":idx[t]["LYSI"],
                    "cumulative_model_mm":{x["policy"]:sum(m[u]["runoff_mm_by_domain"]) for x,m in zip(runs,maps)}})
        out.append({"candidate_clock_shift_minutes":shift,"thermistors":levels,"gpr":gpr,"positive_lysi_native_labels":lysi,
            "T0_status":"NO_INTERFACE_OPERATOR","gpr_score":None,"runoff_skill":None})
    return {"clock_certified":False,"footprint_certified":False,"no_shift_selected":True,"candidates":out}

def memory(profiles,previous,rows,files,phase_boundary_remesh=False):
    state=next(x for x in profiles["profiles"] if x["date"]=="20170328")["states"][0]
    later=next(x for x in profiles["profiles"] if x["date"]=="20170330")["states"][0]
    seq,audit=forcing(rows,START,END,1.)
    if len(seq)!=150 or any(v["PSUM"]!=0 for _,v in seq):raise ValueError("zero PSUM spinup")
    layers=state["layers"]
    continuous=execute(seq,START,END,layers,"CONTINUOUS",phase_boundary_remesh=phase_boundary_remesh)
    first=execute([(t,v) for t,v in seq if t<=SPLIT],START,SPLIT,layers,"FIRST_SEGMENT",phase_boundary_remesh=phase_boundary_remesh)
    second=None;restart={"status":"UNKNOWN_INCOMPLETE_SEGMENT"}
    if first["checkpoint"] is not None:
        second=execute([(t,v) for t,v in seq if t>=SPLIT],SPLIT,END,layers,"SECOND_SEGMENT",checkpoint=first["checkpoint"],phase_boundary_remesh=phase_boundary_remesh)
    if continuous["checkpoint"] is not None and second is not None and second["checkpoint"] is not None:
        exact=continuous["checkpoint"]==second["checkpoint"]
        runoff_error=abs(sum(continuous["runoff_mm_by_domain"])-sum(first["runoff_mm_by_domain"])-sum(second["runoff_mm_by_domain"]))
        mass_error=abs(continuous["final_mass_mm"]-second["final_mass_mm"])
        energy_error=abs(continuous["final_energy_j_m2"]-second["final_energy_j_m2"])
        if not exact or runoff_error>1e-8 or mass_error>1e-9 or energy_error>1e-6:raise ArithmeticError("restart equivalence")
        restart={"status":"EXACT_STATE_RESTART_PASS","checkpoint_sha256":first["checkpoint"]["sha256_state"],
                 "final_checkpoint_sha256":continuous["checkpoint"]["sha256_state"],"runoff_residual_mm":runoff_error,
                 "mass_residual_mm":mass_error,"energy_residual_j_m2":energy_error}
    # Later profile is never read by the integrator. Only report modeled
    # state from earlier native endpoint vs later manual profile time/support.
    profile_diagnostic=None
    if first["checkpoint"] is not None:
        cols=first["checkpoint"]["columns"];a=(.9,.1)
        profile_diagnostic={"model_native_utc":s.utc(SPLIT),"manual_profile_utc":later["utc"],
            "manual_swe_mm":later["declared_swe_mm"],"manual_height_m":later["height_m"],
            "model_area_weighted_swe_mm":first["final_mass_mm"],
            "model_domain_depths_m":[math.fsum(x["depth_m"] for x in col) for col in cols],
            "model_area_weighted_liquid_mm":math.fsum(w*math.fsum(diagnose(x)["liquid_kg_m2"] for x in col) for w,col in zip(a,cols)),
            "model_area_weighted_cold_content_j_m2":math.fsum(w*math.fsum(max(0.,-x["enthalpy_j_m2"]) for x in col) for w,col in zip(a,cols)),
            "status":"NEARBY_NOT_SAME_TIME_OR_FOOTPRINT; NO_ASSIMILATION"}
    old=next(x for x in previous["runs"] if x["policy"]=="LATERAL")
    common=common_tss([continuous,old])
    return {"forcing_audit":audit,"continuous":continuous,"segments":[first,second],"restart_equivalence":restart,
        "later_profile_diagnostic":profile_diagnostic,"cold_reinitialization_reference":old,
        "common_tss_vs_cold_restart":common,"nominal_instruments":instruments([continuous,old],files,rows)}

SENSITIVITY_CASES = (("AREA_005",.05,1,30.,.4),("AREA_020",.2,1,30.,.4),
                     ("TIME_FINE",.1,1,15.,.2),("MESH_34",.1,2,15.,.2),("MESH_51",.1,3,15.,.2))
SENSITIVITY_EXPERIMENTS = tuple("sensitivity-"+x[0].lower() for x in SENSITIVITY_CASES)

def sensitivity(profiles,previous,rows,files,scenario=None):
    state=next(x for x in profiles["profiles"] if x["date"]=="20170330")["states"][0]
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
    seq,audit=forcing(rows,start,end)
    if any(v["PSUM"]!=0 for _,v in seq):raise ValueError("zero PSUM March30")
    old=next(x for x in previous["runs"] if x["policy"]=="LATERAL")
    base={"policy":"FROZEN_LATERAL_17","fraction":.1,"mesh_factor":1,"dt_max":30.,"cfl":.4,**{k:v for k,v in old.items() if k!="policy"}}
    runs=[base]
    # Joint time refinement at native mesh; spatial pair at identical dt/CFL.
    for label,f,mesh,dt,cfl in SENSITIVITY_CASES:
        if scenario is not None and label != scenario:
            continue
        runs.append(execute(seq,start,end,state["layers"],label,fraction=f,mesh=mesh,dt=dt,cfl=cfl))
    if scenario is not None:
        if len(runs)!=2:
            raise ValueError("unknown scenario")
        return {"forcing_audit":audit,"runs":runs,"refinement":[],
            "scenario":scenario,"status":"INDIVIDUAL_SCENARIO_ONLY",
            "common_tss":common_tss(runs),"nominal_instruments":instruments(runs,files,rows)}
    comparisons=[]
    for x,y in ((runs[0],runs[3]),(runs[3],runs[4]),(runs[4],runs[5])):
        complete=x["status"]==y["status"]=="COMPLETE"
        a,b=sum(x["runoff_mm_by_domain"]),sum(y["runoff_mm_by_domain"])
        crossings=[]
        for threshold in (.1,1.):
            u,v=crossing(x,threshold),crossing(y,threshold)
            sec=abs((datetime.fromisoformat(u)-datetime.fromisoformat(v)).total_seconds()) if u and v else None
            crossings.append({"threshold_mm":threshold,"native_label_a":u,"native_label_b":v,"difference_seconds":sec})
        # At native 30-min resolution only; no sub-bin arrival convergence.
        status="CONDITIONAL_NATIVE_LABEL_REFINEMENT_PASS" if complete and abs(a-b)<=.05 and abs(a-b)<=.02*b and all(q["difference_seconds"] is not None and q["difference_seconds"]<=1800 for q in crossings) else "UNKNOWN_OR_NOT_CONVERGED"
        comparisons.append({"a":x["policy"],"b":y["policy"],"runoff_mm":[a,b],"difference_mm":abs(a-b),"crossings":crossings,"status":status})
    return {"forcing_audit":audit,"runs":runs,"refinement":comparisons,"common_tss":common_tss(runs),
        "nominal_instruments":instruments(runs,files,rows)}

def april(profiles,rows,files):
    state=next(x for x in profiles["profiles"] if x["date"]=="20170404")["states"][0]
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
    seq,audit=forcing(rows,start,end,1.)
    # Same lateral mechanism, fixed f=.1, no new fitted parameters.
    # Uniform precipitation per domain area, end-label uniform bin, two phase endpoints.
    runs=[execute(seq,start,end,state["layers"],label,phase=phase) for label,phase in (("APRIL_SNOW",1.),("APRIL_RAIN",0.))]
    return {"forcing_audit":audit,"runs":runs,"common_tss":common_tss(runs),
        "nominal_instruments":instruments(runs,files,rows),
        "status":"HELD_OUT_RETROSPECTIVE_SENSITIVITY_NOT_CERTIFIED_FORECAST"}

def run(experiment,profiles,previous,raw,files):
    for x in profiles["profiles"]:
        if sha(files[x["member"]])!=x["states"][0]["sha256"]:raise ValueError("profile identity")
    _,_,rows=s.observations(raw)
    if experiment in ("memory","memory-phase-remesh"):
        result=memory(profiles,previous,rows,files,phase_boundary_remesh=experiment=="memory-phase-remesh")
        result["restart_acceptance"] = result["restart_equivalence"]["status"]=="EXACT_STATE_RESTART_PASS"
    elif experiment=="sensitivity":
        result=sensitivity(profiles,previous,rows,files)
    elif experiment in SENSITIVITY_EXPERIMENTS:
        result=sensitivity(profiles,previous,rows,files,experiment.removeprefix("sensitivity-").upper())
    elif experiment=="april":
        result=april(profiles,rows,files)
    else:
        raise ValueError("unknown experiment")
    return {"schema":"geo-obs-wfj-continuous-hydraulic-memory/0.1","experiment":experiment,"prior_spring_receipt":p.PIN,
        "prior_preferential_receipt":PIN,"source_sha256":sha(raw),"result":result,
        "limitations":["No new calibration. Checkpoint preserves complete columns, liquid/ice enthalpy, pending surface water and soil state, hashed and bound to time/config; no future CAAML assimilation.",
            "Memory experiment uses observed forcing and retrospective frozen radiation/RH hypotheses, zero PSUM. No explicit pore-channel geometry beyond parallel-domain state.",
            "Refinement uses joint dt/CFL reduction and conservative mesh splits; arrival compared only at native 30min endpoint labels, not physical transit time.",
            "April uses end-label uniform PSUM, all-snow/all-rain endpoints, identical water equivalent per domain area; no certified phase, LYSI support, radar footprint or clock.",
            "GPR absence not zero height; no numerical GPR or runoff skill score. Operational promotion prohibited."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    assert (SPLIT-START).total_seconds()==180000 and (END-START).total_seconds()==268200
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-105000.,"conductivity_w_m_k":.2}
    assert len(sp.refine([x],3))==3
    assert len(SENSITIVITY_EXPERIMENTS)==len(set(SENSITIVITY_EXPERIMENTS))==5
    from unittest.mock import patch
    with patch.object(e.h,"skin",return_value={"solid_vapor":0.,"liquid_vapor":0.,"skin_c":0.,"net":0.}), patch.object(e.h,"advance",return_value={"status":"UNKNOWN_OUTSIDE_PHASE_DOMAIN","reason":"synthetic phase rejection"}):
        kwargs={"routing":e.no_route}
        assert e.h.step([x],{"air_c":0.},0.,0.,0.,0.,1.,**kwargs)=={"status":"UNKNOWN_OUTSIDE_PHASE_DOMAIN"}
        detail=e.h.step([x],{"air_c":0.},0.,0.,0.,0.,1.,rejection_details=True,**kwargs)
        assert detail["reason"]=="synthetic phase rejection" and detail["phase_trial_layers"]==[x]
    assert crossing({"points":[{"utc":"2017-03-30T12:00:00+00:00","runoff_mm_by_domain":[0.,.11]}]},.1)=="2017-03-30T12:00:00+00:00"

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--experiment",choices=("memory","memory-phase-remesh","sensitivity","april")+SENSITIVITY_EXPERIMENTS)
    parser.add_argument("--previous");parser.add_argument("--preferential");parser.add_argument("--archive")
    parser.add_argument("--instruments");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out or not a.experiment:parser.error("--out and --experiment required")
    _,files=s.original(a.instruments);out=run(a.experiment,p.frozen(a.previous),prior(a.preferential),s.source(a.archive),files)
    out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ memory receipt",a.experiment,out["sha256_receipt"])
    if a.experiment in ("memory","memory-phase-remesh"):
        print("WFJ explicit restart acceptance",out["result"]["restart_acceptance"],out["result"]["restart_equivalence"]["status"])
    elif a.experiment in SENSITIVITY_EXPERIMENTS:
        print("WFJ individual scenario status",out["result"]["scenario"],out["result"]["runs"][-1]["status"])
if __name__=="__main__":main()
