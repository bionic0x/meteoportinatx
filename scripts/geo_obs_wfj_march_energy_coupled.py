#!/usr/bin/env python3
"""March WFJ retrospective atmosphere / isolated dual-domain thermal shadow.
Only native zero-precipitation interval labels are admitted. No production changes."""
import argparse
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
import geo_obs_h11_hydraulic_skin as h
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_sno_nocturnal_shadow as n
import geo_obs_wfj_sno_geometry_ground as g
import geo_obs_wfj_dual_domain_march as d
import geo_obs_wfj_dual_domain_cfl as c
from geo_obs_spatial_operator import canonical,sha
from geo_obs_wfj_phase_boundary_remesh import recover_surface

MAX_THERMAL_DT=30.
MAX_HYDRAULIC_STEPS=150000
GEOTHERMAL=.06

def no_route(layers,seconds,**kw):
    return [dict(x) for x in layers],[0.]*len(layers),0.

def soil_spec(files):
    q=g.soil_boundary(files[s.SNO]);v=q["raw_top_soil_fields"]
    # Fixed phase sensible storage, using material property magnitudes from
    # January SNO, not a March soil moisture or latent-heat observation.
    dz=v["Layer_Thick"]
    cap=dz*(v["Vol_Frac_S"]*v["Rho_S"]*v["HeatCapac_S"]
        +v["Vol_Frac_I"]*h.ICE_DENSITY*h.CI+v["Vol_Frac_W"]*h.WATER_DENSITY*4186.)
    if cap<=0:raise ValueError("soil capacity")
    return {"capacity_j_m2_k":cap,"half_resistance_m2_k_w":q["soil_half_resistance_m2_k_w"],
        "source_raw":v,"geothermal_w_m2":GEOTHERMAL,
        "origin":"January SNO material magnitudes, fixed phases, one sensible node; March TSG initial temperature only"}

def soil_flux(layers,t,spec):
    basal=layers[-1];temp=h.diagnose(basal)["temperature_c"]
    conductance=1/(spec["half_resistance_m2_k_w"]+basal["depth_m"]/(2*basal["conductivity_w_m_k"]))
    capacity=basal["mass_kg_m2"]*h.CI
    return conductance*(t-temp),.5/(conductance*(1/capacity+1/spec["capacity_j_m2_k"]))

def temperatures(layers):
    depth=math.fsum(x["depth_m"] for x in layers);out={}
    for height in (.2,.4,.6,.8,1.):
        if not 0<height<depth:out[str(height)]=None;continue
        z=depth-height;bottom=0.
        for x in layers:
            bottom+=x["depth_m"]
            if z<=bottom+1e-12:
                out[str(height)]=h.diagnose(x)["temperature_c"];break
    return out

def replay(seq,start,initial,params,policy,soil_specification=None,*,hydraulic_step=None,soil_phase=None,remesh_fn=None,thermal_transform=None,diagnostic_fn=None,
           duration_seconds=None,checkpoint=None,checkpoint_context=None,thermal_dt=None,hydraulic_cfl=None,
           hydraulic_budget=None,precipitation_snow_fraction=None,rejection_diagnostics=False,phase_boundary_remesh=False,precipitation_phase_schedule=None,mesh_exchange=None,shortwave_absorbed=None):
    if mesh_exchange is not None and (checkpoint is not None or phase_boundary_remesh or remesh_fn or soil_specification or precipitation_snow_fraction is not None or precipitation_phase_schedule is not None):
        raise ValueError("mesh experiment: fixed stratigraphy and dry forcing only")
    if shortwave_absorbed is not None:
        if set(shortwave_absorbed)!={s.utc(t) for t,_ in seq}:
            raise ValueError("incomplete shortwave label support")
        for t,v in seq:
            q=shortwave_absorbed[s.utc(t)]
            if v["ISWR"] is None or not math.isfinite(q) or not 0<=q<=v["ISWR"]:
                raise ValueError("absorbed shortwave outside native forcing")
    opt_state=duration_seconds is not None or checkpoint is not None
    if opt_state and (duration_seconds is None or not isinstance(duration_seconds,(int,float)) or not 0<duration_seconds<=7*86400 or not checkpoint_context):
        raise ValueError("explicit restart duration/context required")
    if phase_boundary_remesh and (not opt_state or not rejection_diagnostics):
        raise ValueError("phase-boundary remesh requires explicit shadow state and diagnostics")
    dt_cap=MAX_THERMAL_DT if thermal_dt is None else thermal_dt
    cfl=.4 if hydraulic_cfl is None else hydraulic_cfl
    budget=MAX_HYDRAULIC_STEPS if hydraulic_budget is None else hydraulic_budget
    if not 0<dt_cap<=MAX_THERMAL_DT or not 0<cfl<=.4 or not 0<budget<=1000000:
        raise ValueError("integrator numerical domain")
    if precipitation_snow_fraction is not None and not 0<=precipitation_snow_fraction<=1:
        raise ValueError("conditional precipitation phase")
    if precipitation_phase_schedule is not None:
        if not opt_state or precipitation_snow_fraction is not None or phase_boundary_remesh or not isinstance(precipitation_phase_schedule,dict) or any(not isinstance(k,str) or not math.isfinite(v) or not 0<=v<=1 for k,v in precipitation_phase_schedule.items()):
            raise ValueError("phase schedule domain")
    has_precip=precipitation_snow_fraction is not None or precipitation_phase_schedule is not None
    config={"parameters":list(params),"thermal_dt":dt_cap,"hydraulic_cfl":cfl,"soil":soil_specification,
            "phase_soil_active":soil_phase is not None,"precipitation_snow_fraction":precipitation_snow_fraction,
            "context":checkpoint_context}
    if shortwave_absorbed is not None:config["absorbed_shortwave_sha256"]=sha(canonical(shortwave_absorbed))
    if precipitation_phase_schedule is not None:config["phase_schedule_sha256"]=sha(canonical(precipitation_phase_schedule))
    if phase_boundary_remesh:
        config["phase_boundary_remesh"]="SURFACE_ICE_DEPLETION_COARSENING_V1"
    columns=[[dict(x) for x in initial] for _ in range(2)]
    areas=(1-params[0],params[0]);pond=[0.,0.];soil=soil_specification
    if params[-1]!=0:raise ValueError("lateral exchange requires a common geometry operator")
    route_step=d.step if hydraulic_step is None else hydraulic_step
    if soil_phase is not None and soil is None:raise ValueError("phase soil requires material specification")
    merge_fn=g.merge_top if remesh_fn is None else remesh_fn
    base0=seq[0][1]["TSG"];base1=seq[1][1]["TSG"]
    if soil and (base0 is None or base1 is None):raise ValueError("missing initial ground temperature")
    w=(start-seq[0][0]).total_seconds()/1800.
    st=[base0+(base1-base0)*w-273.15]*2 if soil else [0.,0.]
    if soil_phase is not None:st=[soil_phase.initial(t) for t in st]
    if checkpoint is not None:
        previous=dict(checkpoint);digest=previous.pop("sha256_state",None)
        if digest!=sha(canonical(previous)) or previous.get("schema")!="wfj-h11-checkpoint/0.1" or previous.get("config")!=config or previous.get("utc")!=s.utc(start):
            raise ValueError("restart identity/config/time mismatch")
        columns=[[dict(x) for x in col] for col in previous["columns"]]
        pond=list(previous["surface_pending_mm"]);st=list(previous["soil_state"])
        if len(columns)!=2 or len(pond)!=2 or len(st)!=2 or any(v<0 or not math.isfinite(v) for v in pond) or not all(math.isfinite(v) for v in st):
            raise ValueError("restart state domain")
        for col in columns:h.geometry(col)
    soil0=list(st);m0,e0=d.total(columns,areas,pond)
    external=[];vapor=[];runoff=[[],[]];ground=[];points=[];elapsed=0.;thermal_steps=hyd_steps=0;events=[];lateral_transfer=[];lateral_refrozen=[]
    status="COMPLETE";reason=None;end_time=start+timedelta(seconds=duration_seconds if opt_state else 86400);extra_hydraulic={}
    precip_flux=[]
    if opt_state and (not seq[0][0]<=start<seq[1][0] or seq[-1][0]<end_time or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:]))):
        raise ValueError("incomplete native forcing bracket")
    for (ta,a),(tb,b) in zip(seq,seq[1:]):
        if ta>=end_time:break
        lo=max(ta,start);hi=min(tb,end_time)
        if not s.valid(a) or not s.valid(b) or (not has_precip and (a["PSUM"]!=0 or b["PSUM"]!=0)):
            status="FORCING_REJECTED";reason={"left":ta.isoformat(),"right":tb.isoformat(),
                "raw_policy_values":{k:[a.get(k),b.get(k)] for k in ("ISWR","OSWR","TA","RH","VW","ILWR","PSUM")}};break
        fa,fb=n.exact_forcing(a,2540.),n.exact_forcing(b,2540.)
        local=0.;duration=(hi-lo).total_seconds()
        while duration-local>1e-8:
            new=[];remesh=[]
            for col in columns:
                q,ev=merge_fn(col);new.append(q);remesh.append(ev)
            while True:
                limits=[h.geometry(x)[2] for x in new]
                if any(v is None or v<=0 for v in limits):raise ValueError("thermal stability")
                gs=([soil_phase.flux(col,t) for col,t in zip(new,st)] if soil_phase is not None else
                    [soil_flux(col,t,soil) for col,t in zip(new,st)] if soil else [(0.,math.inf)]*2)
                dt=min(duration-local,dt_cap,.8*min(limits),min(x[1] for x in gs))
                if dt<1e-5:
                    status="UNKNOWN_THERMAL_STIFFNESS";break
                f=((lo-ta).total_seconds()+local+dt/2)/1800
                met={k:fa[k]+(fb[k]-fa[k])*f for k in fa}
                sw=a["ISWR"]+(b["ISWR"]-a["ISWR"])*f
                lw=a["ILWR"]+(b["ILWR"]-a["ILWR"])*f
                precip=0. if not has_precip else b["PSUM"]*dt/1800.
                phase=precipitation_snow_fraction
                if precipitation_phase_schedule is not None and b["PSUM"]>0:
                    if s.utc(tb) not in precipitation_phase_schedule:raise ValueError("missing phase schedule")
                    phase=precipitation_phase_schedule[s.utc(tb)]
                snow=0. if phase is None else precip*phase
                rain=precip-snow
                optics={}
                if shortwave_absorbed is not None:
                    qa,qb=shortwave_absorbed[s.utc(ta)],shortwave_absorbed[s.utc(tb)]
                    absorbed=qa+(qb-qa)*f
                    optics={"absorptivity":min(1.,max(0.,absorbed/sw)) if sw>0 else .2}
                trial=[h.step(col,met,sw,lw,snow,rain,dt,routing=no_route,ground_flux_w_m2=x[0],**optics,**({"rejection_details":True} if rejection_diagnostics else {})) for col,x in zip(new,gs)]
                if not phase_boundary_remesh or all(q["status"]=="COMPLETE" for q in trial):
                    break
                # Retry both domains from the same unconsumed macrostep.
                # Every admitted retry removes a layer; no unbounded retry loop.
                bad=[i for i,q in enumerate(trial) if q["status"]!="COMPLETE"]
                recovered=[(i,recover_surface(new[i],trial[i])) for i in bad]
                if any(item is None for _,item in recovered):
                    break
                for i,item in recovered:
                    new[i],event=item
                    remesh[i].append(event)
            if status!="COMPLETE":break
            if any(q["status"]!="COMPLETE" for q in trial):
                status="THERMAL_REJECTED"
                reason={"left":ta.isoformat(),"local_seconds":local,"domain_status":[q["status"] for q in trial]}
                if rejection_diagnostics:
                    reason.update(trial_dt_seconds=dt,forcing={"met":met,"sw_w_m2":sw,"lw_w_m2":lw,
                        "snow_mm":snow,"rain_mm":rain},
                        domain_diagnostics=[{"status":q["status"],"reason":q.get("reason"),
                            "pretrial_layers":[dict(layer) for layer in col],"ground_flux_w_m2":g[0],
                            "phase_trial_layers":q.get("phase_trial_layers"),
                            "surface_flux_w_m2":q.get("surface_flux_w_m2"),
                            "max_explicit_dt_seconds":q.get("max_explicit_dt_seconds"),
                            "invalid_layers":q.get("invalid_layers")}
                            for q,col,g in zip(trial,new,gs)])
                break
            if soil_phase is not None:
                try:next_st=[soil_phase.advance(t,dt*(GEOTHERMAL-q[0])) for t,q in zip(st,gs)]
                except ValueError:
                    status="SOIL_ENTHALPY_DOMAIN_REJECTED";break
            else:next_st=[t+dt*(GEOTHERMAL-q[0])/soil["capacity_j_m2_k"] for t,q in zip(st,gs)] if soil else st
            if soil and soil_phase is None and any(not -50<=t<=0 for t in next_st):
                status="SOIL_FIXED_PHASE_DOMAIN_REJECTED";reason={"trial_temperature_c":next_st};break
            # Atomic macrostep: reject the whole interval if hydraulic subcycling
            # cannot finish; never commit partially advanced columns or soil.
            current=[q["layers"] for q in trial]
            if thermal_transform is not None:current=[thermal_transform(a,b) for a,b in zip(new,current)]
            if mesh_exchange is not None:
                current=mesh_exchange(current,True)
            pending=list(pond);drains=[0.,0.];used=0.;sub=0;local_transfer=[];local_refrozen=[];local_extra={}
            if any(h.diagnose(x)["liquid_kg_m2"]>0 for col in current for x in col):
                while dt-used>1e-9:
                    limit=c.advective_limit(current,params);ds=min(dt-used,cfl*limit)
                    if cfl*limit<1e-5 or hyd_steps+sub>=budget:
                        status="UNKNOWN_HYDRAULIC_STEP_BUDGET";break
                    current,pending,q=route_step(current,pending,params,ds,0.)
                    drains=[v+w for v,w in zip(drains,q["runoff"])];used+=ds;sub+=1
                    if hydraulic_step is not None:
                        local_transfer.append(q["lateral_net_mm"]);local_refrozen.append(q["lateral_refrozen_mm"])
                        for k,v in q.get("hydraulic_diagnostics",{}).items():
                            if not math.isfinite(v):raise ValueError("nonfinite hydraulic diagnostic")
                            local_extra.setdefault(k,[]).append(v)
                if status!="COMPLETE":break
            if mesh_exchange is not None:
                current=mesh_exchange(current,False)
            for i,ev in enumerate(remesh):
                events.extend({"elapsed_seconds":elapsed,"domain":i,**v} for v in ev)
            columns=current;pond=pending;st=next_st;thermal_steps+=1;hyd_steps+=sub
            lateral_transfer.extend(local_transfer);lateral_refrozen.extend(local_refrozen)
            for k,v in local_extra.items():extra_hydraulic.setdefault(k,[]).extend(v)
            vapor.append(math.fsum(a*q["vapor"] for a,q in zip(areas,trial)))
            if has_precip:precip_flux.append(precip)
            external.append(math.fsum(a*q["external_j_m2"] for a,q in zip(areas,trial))-h.LF*math.fsum(drains))
            ground.append(math.fsum(a*q[0]*dt for a,q in zip(areas,gs)))
            for i,v in enumerate(drains):runoff[i].append(v)
            local+=dt;elapsed+=dt
        if status!="COMPLETE":break
        if hi==tb:
            optics={}
            if shortwave_absorbed is not None:
                optics={"absorptivity":shortwave_absorbed[s.utc(tb)]/b["ISWR"] if b["ISWR"]>0 else .2}
            skins=[h.skin(col,fb,b["ISWR"],b["ILWR"],1.,**optics) for col in columns]
            ts=[q["skin_c"] if q else None for q in skins]
            radtemp=(math.fsum(a*(v+273.15)**4 for a,v in zip(areas,ts)))**.25-273.15 if all(v is not None for v in ts) else None
            points.append({"utc":s.utc(tb),"radiance_equivalent_skin_c":radtemp,"domain_skin_c":ts,
                "observed_tss_c":None if b["TSS"] is None else b["TSS"]-273.15,
                "matrix_internal_c_by_height_m":temperatures(columns[0]),
                "matrix_front":d.operator(columns[0],.02),
                "preferential_front_separate":d.operator(columns[1],.02),
                "runoff_mm_by_domain":[math.fsum(v) for v in runoff],
                "domain_depth_m":[math.fsum(x["depth_m"] for x in col) for col in columns],
                "soil_temperature_c":[soil_phase.temperature(v) for v in st] if soil_phase is not None else list(st) if soil else None,
                **({"extra":diagnostic_fn(columns,areas)} if diagnostic_fn is not None else {})})
    m,e=d.total(columns,areas,pond);rr=math.fsum(math.fsum(x) for x in runoff)
    mr=m-m0-math.fsum(vapor)+rr;er=e-e0-math.fsum(external)
    if has_precip:mr-=math.fsum(precip_flux)
    if opt_state and status=="COMPLETE" and abs(elapsed-duration_seconds)>1e-6:
        status="UNKNOWN_INCOMPLETE_SUPPORT"
    soil_change=(math.fsum(a*(t-u) for a,t,u in zip(areas,st,soil0)) if soil_phase is not None else
        math.fsum(a*soil["capacity_j_m2_k"]*(t-u) for a,t,u in zip(areas,st,soil0)) if soil else 0.)
    soil_residual=soil_change+math.fsum(ground)-GEOTHERMAL*elapsed if soil else 0.
    if abs(mr)>1e-8 or abs(er)>1e-5 or abs(soil_residual)>1e-5:raise ArithmeticError("coupled conservation")
    state=None
    if opt_state and status=="COMPLETE":
        state={"schema":"wfj-h11-checkpoint/0.1","utc":s.utc(end_time),"config":config,
               "columns":columns,"surface_pending_mm":pond,"soil_state":st}
        state["sha256_state"]=sha(canonical(state))
    return {**({"checkpoint":state,"initial_mass_mm":m0,"initial_energy_j_m2":e0,
                "final_mass_mm":m,"final_energy_j_m2":e,"vapor_exchange_mm":math.fsum(vapor),
                "precipitation_applied_mm":math.fsum(precip_flux),"external_energy_j_m2":math.fsum(external)} if opt_state else {}),
        **({"hydraulic_diagnostics":{k:math.fsum(v) for k,v in extra_hydraulic.items()}} if extra_hydraulic else {}),
        **({"phase_soil_final":[soil_phase.describe(v) for v in st],"phase_soil_initial":[soil_phase.describe(v) for v in soil0]} if soil_phase is not None else {}),
        **({"lateral_net_matrix_to_preferential_mm":math.fsum(lateral_transfer),
              "lateral_refrozen_mm":math.fsum(lateral_refrozen)} if hydraulic_step is not None else {}),
        "policy":policy,"status":status,"rejection":reason,"elapsed_seconds":elapsed,
        "thermal_steps":thermal_steps,"hydraulic_substeps":hyd_steps,"remesh_events":events,
        "runoff_mm_by_domain":[math.fsum(v) for v in runoff],"mass_residual":mr,"energy_residual":er,
        "soil_energy_change_j_m2":soil_change,"ground_energy_to_snow_j_m2":math.fsum(ground),
        "soil_residual_j_m2":soil_residual,"points":points,"last_columns":columns}

def run(old,raw,files):
    p=next(x for x in old["profiles"] if x["member"]==old["selected"])
    start=datetime.fromisoformat(p["profile_label"]).astimezone(s.LOCAL).replace(tzinfo=None)
    end=start+timedelta(days=1);_,_,rows=s.observations(raw)
    seq=[(t,v) for t,v in rows if start-timedelta(minutes=15)<=t<=end+timedelta(minutes=15)]
    if len(seq)!=50 or any(b[0]-a[0]!=s.STEP for a,b in zip(seq,seq[1:])):raise ValueError("bracket")
    if any(v["PSUM"]!=0 for _,v in seq):raise ValueError("precipitation support")
    shadow,audit=n.night_copy(seq)
    soil=soil_spec(files);runs=[]
    for label,selected,params,soil_arg in (
        ("STRICT_MATRIX",seq,d.CASES["MATRIX_CONTROL"],None),
        ("NIGHT_MATRIX",shadow,d.CASES["MATRIX_CONTROL"],None),
        ("NIGHT_PREFERENTIAL",shadow,d.CASES["PREFERENTIAL_ISOLATED"],None),
        ("NIGHT_PREFERENTIAL_SOIL",shadow,d.CASES["PREFERENTIAL_ISOLATED"],soil)):
        q=replay(selected,start,p["layers"],params,label,soil_arg);runs.append(q)
        print("WFJ March coupled",{k:v for k,v in q.items() if k not in ("points","last_columns","remesh_events")},flush=True)
    maps=[{v["utc"]:v for v in q["points"] if v["radiance_equivalent_skin_c"] is not None and v["observed_tss_c"] is not None} for q in runs]
    common=sorted(set.intersection(*(set(x) for x in maps)));initial_tss=seq[0][1]["TSS"]-273.15
    scores={q["policy"]:s.metric([(m[t]["radiance_equivalent_skin_c"],m[t]["observed_tss_c"]) for t in common]) for q,m in zip(runs,maps)}
    scores["PERSISTENCE_PRIOR_0930"]=s.metric([(initial_tss,maps[0][t]["observed_tss_c"]) for t in common])
    return {"schema":"geo-obs-wfj-march-energy-coupled/0.1","previous_profile_receipt":c.PIN,"source_sha256":sha(raw),
        "initial_profile_utc":s.utc(start),"soil_hypothesis":soil,"night_audit":audit,
        "runs":runs,"common_labels":common,"scores":scores,
        "limitations":["Exact 09:45 initial profile, observed meteorology linearly interpolated from native bracket labels, no HS/TSS forcing; no precipitation admitted.",
        "Separate surface energy balance per area, operator-split hydraulic subcycling, isolated domains only: no lateral flow or melt redistribution across changing geometry.",
        "Fixed albedo .8, equal emissivity radiance-weighted surface temperature diagnostic; no certified radiometer footprint.",
        "Finite sensible soil node uses January SNO material magnitudes and initial March TSG; phase fractions fixed, rejects positive temperature; not a soil freezing model.",
        "Negative SW outside existing frozen nocturnal hypothesis rejected, no tuned extension. No certified GPR/lysimeter timing, no drainage validation or promotion."],
        "operational":False,"physical_validation":False,"ledger_eligible":False}

def self_test():
    x={"depth_m":.2,"mass_kg_m2":50.,"enthalpy_j_m2":-105000.,"conductivity_w_m_k":.2}
    q,lim=soil_flux([x],-.5,{"half_resistance_m2_k_w":.005,"capacity_j_m2_k":10000.})
    assert q>0 and lim>0
    assert no_route([x],30.)==([x],[0.],0.)
    assert temperatures([x])["0.2"] is None

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",type=Path);parser.add_argument("--previous")
    parser.add_argument("--archive");parser.add_argument("--instruments");parser.add_argument("--self-test",action="store_true");a=parser.parse_args()
    if a.self_test:self_test();return
    if not a.out:parser.error("--out required")
    _,files=s.original(a.instruments)
    out=run(c.frozen(a.previous),s.source(a.archive),files);out["sha256_receipt"]=sha(canonical(out))
    with a.out.open("x") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print("WFJ March common",len(out["common_labels"]),out["scores"])
    print("WFJ March receipt",out["sha256_receipt"])
if __name__=="__main__":main()
