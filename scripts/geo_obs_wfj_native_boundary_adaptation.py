"""Frozen H11 native-interval dynamic mesh/SSA diagnostic shadow.

Uses the actual coupled integrator through its existing checkpoint interface.
No hydraulic feedback from the uncalibrated SSA/hysteresis hypothesis.
"""
import argparse
import copy
from datetime import datetime, timedelta
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import zipfile

from alp_h11_layer_enthalpy import diagnose, WATER_DENSITY
from geo_obs_h11_stratified_ssa import properties
from geo_obs_h11_hysteresis_ssa import update
from geo_obs_wfj_memory_remap import remap_accepted
from geo_obs_wfj_refinement_aggregate import comparison

CONTROLS={"accepted":True,"max_layers":68,"min_depth_m":.025,
          "split_indicator":2.,"merge_indicator":.1}
AGING={"alpha_wet":20.,"alpha_dry":10.,"n":2.,"theta_r":.02,
       "ssa_floor":5.,"tau_dry_s":864000.,"tau_wet_s":86400.,"lwc_scale":.05}
REF68=(17375370711,16604,"fb8e91bd3daff50ae5f9abeb7dd24e5d216640afe3133022498fa7a228c512cf",
       "150eff42d6b173e1f0850afc141d0847b7091c260368caeadb955d664a8c9ace")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
        ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def checked_checkpoint(state):
    if not isinstance(state,dict):
        raise ValueError("missing checkpoint")
    payload=copy.deepcopy(state)
    pin=payload.pop("sha256_state",None)
    if payload.get("schema")!="wfj-h11-checkpoint/0.1" or digest(payload)!=pin:
        raise ValueError("checkpoint identity")
    return payload


def initial_memory(layers):
    # Prescribed sensitivity, not measured initial SSA or reversal history.
    rows=[]
    for layer in layers:
        d=diagnose(layer)
        q=properties(d["ice_kg_m2"]/layer["depth_m"],40.,
                     d["liquid_kg_m2"]/(WATER_DENSITY*layer["depth_m"]),
                     alpha=AGING["alpha_dry"],n=AGING["n"],theta_r=AGING["theta_r"])
        rows.append({"ssa_m2_kg":40.,"previous_se":q["se"],"wetting_weight":.5})
    return rows


def boundary(result,lineages,memories,seconds,utc,*,adaptive,final=False):
    """Atomic post-acceptance adapter; no update on rejected intervals.

    Legacy top merges invalidate correspondence and block the shadow.
    A constant layer count alone does not establish identity if merge events exist.
    """
    if result["status"]!="COMPLETE" or not math.isclose(result["elapsed_seconds"],seconds,rel_tol=0.,abs_tol=1e-6):
        raise ValueError("incomplete interval")
    state=checked_checkpoint(result["checkpoint"])
    if state["utc"]!=utc or state["columns"]!=result["last_columns"]:
        raise ValueError("accepted checkpoint mismatch")
    if result["remesh_events"] or len(state["columns"])!=2:
        raise ValueError("untracked legacy topology change")
    if len(lineages)!=2 or len(memories)!=2:
        raise ValueError("two-domain memory required")
    next_ids=[];next_memory=[];events=[]
    for i,col in enumerate(state["columns"]):
        if len(col)!=len(lineages[i]) or len(col)!=len(memories[i]):
            raise ValueError("untracked layer identity")
        # Update the passive local constitutive hypothesis once per accepted
        # native interval. No use of these coefficients in the hydraulic solver.
        aged=[update(old,layer,seconds,**AGING)["memory"] for old,layer in zip(memories[i],col)]
        if adaptive and not final:
            r=remap_accepted(col,lineages[i],aged,**CONTROLS)
            state["columns"][i]=r["layers"]
            next_ids.append(r["lineage"]);next_memory.append(r["memory"])
            events.append({"domain":i,"event":r["event"],"mesh_closure":r["mesh_closure"],
                           "memory_closure":r["memory_closure"]})
        else:
            next_ids.append(list(lineages[i]));next_memory.append(aged)
    state["sha256_state"]=digest(state)
    return state,next_ids,next_memory,events


def uniform68():
    aid,size,pin,canonical=REF68
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}/zip"],
                       check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=size or hashlib.sha256(raw).hexdigest()!=pin:
        raise ValueError("68 reference ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
            raise ValueError("68 reference CRC")
        doc=json.loads(z.read("wfj-initial-mesh-MESH_68.json"))
    if doc.pop("sha256_receipt")!=canonical or digest(doc)!=canonical:
        raise ValueError("68 reference receipt")
    if doc["case"]!="MESH_68" or any(doc[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("68 reference scope")
    return doc


def adapted51():
    aid=17371742959
    raw=subprocess.run(["gh","api",f"repos/bionic0x/meteoportinatx/actions/artifacts/{aid}/zip"],
                       check=True,capture_output=True,timeout=90).stdout
    if len(raw)!=15401 or hashlib.sha256(raw).hexdigest()!="389e925248a439a9c5f127f22f4a163e809d93c07bb6d2d1afee2bf43b42ac3d":
        raise ValueError("adapted 51 ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):
            raise ValueError("adapted 51 CRC")
        doc=json.loads(z.read("wfj-initial-mesh-ADAPTIVE_INITIAL_51.json"))
    pin="af0e2028e964bbd6bc9fd623cad381c70cc7c3203187c36e8253c7f7c16f6c41"
    if doc.pop("sha256_receipt")!=pin or digest(doc)!=pin:
        raise ValueError("adapted 51 receipt identity")
    if doc["case"]!="ADAPTIVE_INITIAL_51" or any(doc[k] is not False for k in ("physical_validation","operational","ledger_eligible")):
        raise ValueError("adapted 51 scope")
    return doc


def seed_mesh(layers,seeded):
    if seeded:
        from geo_obs_wfj_adaptive_mesh import adapt_initial
        layers,report=adapt_initial(layers,51)
    else:
        report=None
    # Each initial cell is a root. Coarsening across initial interfaces is
    # deliberately forbidden, including sibling cells of the native profile.
    return layers,[[(i,) for i in range(len(layers))] for _ in range(2)],report


def run(case):
    import geo_obs_wfj_continuous_memory as m
    from geo_obs_wfj_adaptive_mesh import original_reference
    if case not in ("CONTROL_17","DYNAMIC_68","SEEDED_CONTROL_51","SEEDED_DYNAMIC_68"):
        raise ValueError("unknown case")
    ref51=original_reference();ref68=uniform68()
    _,files=m.s.original(None);raw=m.s.source(None)
    profiles=m.p.frozen();_,_,rows=m.s.observations(raw)
    profile=next(x for x in profiles["profiles"] if x["date"]=="20170330")
    state=profile["states"][0];layers=state["layers"]
    if m.sha(files[profile["member"]])!=state["sha256"] or len(layers)!=17:
        raise ValueError("native profile identity")
    start=datetime.fromisoformat(state["fixed_utc_plus_one_label"]);end=start+timedelta(days=1)
    seq,audit=m.forcing(rows,start,end)
    if any(v["PSUM"]!=0 for _,v in seq):
        raise ValueError("zero PSUM support")
    old51=ref51["result"]["runs"][1];old68=ref68["result"]
    if (ref51["source_sha256"]!=m.sha(raw) or ref68["source_sha256"]!=m.sha(raw)
        or ref51["result"]["forcing_audit"]!=audit or ref68["forcing_audit"]!=audit
        or ref68["reference_receipt_sha256"]!="e987a4e06aa3cdc3ff6af1de438f25782c1e354bf6710eeaf2d2537d2849d2c4"
        or any(tuple(r[k] for k in ("fraction","dt_max","cfl","start_utc","end_requested_utc"))!=(.1,15.,.2,m.s.utc(start),m.s.utc(end)) for r in (old51,old68))):
        raise ValueError("reference forcing or parameter support")
    seeded=case.startswith("SEEDED_")
    dynamic=case in ("DYNAMIC_68","SEEDED_DYNAMIC_68")
    layers,lineages,seed_report=seed_mesh(layers,seeded)
    references=[("MESH_51",old51),("MESH_68",old68)]
    if seeded:
        reference=adapted51()
        old=reference["result"]
        if (reference["source_sha256"]!=m.sha(raw) or reference["forcing_audit"]!=audit
                or reference["reference_receipt_sha256"]!="e987a4e06aa3cdc3ff6af1de438f25782c1e354bf6710eeaf2d2537d2849d2c4"
                or old["initial_layer_count"]!=51
                or tuple(old[k] for k in ("fraction","dt_max","cfl","start_utc","end_requested_utc"))!=(.1,15.,.2,m.s.utc(start),m.s.utc(end))
                or old["initial_mesh_sha256"]!=m.sha(m.canonical(layers))
                or reference["initial_mesh"]!=seed_report):
            raise ValueError("seed mesh reference identity")
        references.append(("ADAPTIVE_INITIAL_51",old))
    memories=[initial_memory(layers) for _ in range(2)]
    ends=sorted(set([t for t,_ in seq if start<t<end]+[end]))
    checkpoint=None;elapsed=0.;steps=0;runoff=[0.,0.];points=[];events=[];receipts=[]
    mass=[];energy=[];status="COMPLETE";reason=None;lo=start
    for hi in ends:
        seconds=(hi-lo).total_seconds()
        q=m.execute(m.bracket(seq,lo,hi),lo,hi,layers,case,fraction=.1,mesh=1,dt=15.,cfl=.2,checkpoint=checkpoint)
        if q["status"]!="COMPLETE" or steps+q["hydraulic_substeps"]>m.BUDGET:
            status="UNKNOWN_INCOMPLETE_OR_GLOBAL_BUDGET";reason=q["status"];break
        try:
            next_state,next_ids,next_memory,changes=boundary(q,lineages,memories,seconds,m.s.utc(hi),adaptive=dynamic,final=hi==end)
        except (ValueError,ArithmeticError) as exc:
            status="UNKNOWN_MEMORY_OR_TOPOLOGY";reason=str(exc);break
        for pt in q["points"]:
            points.append({**pt,"runoff_mm_by_domain":[a+b for a,b in zip(runoff,pt["runoff_mm_by_domain"])]})
        runoff=[a+b for a,b in zip(runoff,q["runoff_mm_by_domain"])]
        steps+=q["hydraulic_substeps"];elapsed+=q["elapsed_seconds"]
        mass.append(q["mass_residual"]);energy.append(q["energy_residual"])
        checkpoint=next_state;lineages=next_ids;memories=next_memory
        events.extend({"utc":m.s.utc(hi),**x} for x in changes)
        receipts.append({"utc":m.s.utc(hi),"checkpoint_sha256":checkpoint["sha256_state"],
                         "memory_sha256":digest({"lineages":lineages,"memory":memories}),
                         "layers":[len(x) for x in checkpoint["columns"]]})
        lo=hi
    if status=="COMPLETE" and not math.isclose(elapsed,86400.,rel_tol=0.,abs_tol=1e-6):
        status="UNKNOWN_INCOMPLETE_SUPPORT"
    result={"policy":case,"status":status,"reason":reason,"elapsed_seconds":elapsed,
            "runoff_mm_by_domain":runoff,"points":points,"hydraulic_substeps":steps,
            "mass_residual_sum":math.fsum(mass),"energy_residual_sum":math.fsum(energy),
            "events":events,"interval_receipts":receipts,
            "last_checkpoint":checkpoint,"lineages":lineages,"memory":memories}
    return {"schema":"wfj-native-boundary-adaptation/1","case":case,"source_sha256":m.sha(raw),
            "reference_51_artifact":17370318093,"reference_68_artifact":REF68[0],
            "forcing_audit":audit,"controls":CONTROLS,"aging_hypothesis":AGING,
            **({"seed_mesh":seed_report,"seed_reference_artifact":17371742959} if seeded else {}),
            "result":result,"comparisons":[comparison(k,case,{k:v,case:result}) for k,v in references],
            "runtime_mesh_coupled":dynamic,"ssa_hysteresis_feedback":False,
            "physical_validation":False,"operational":False,"ledger_eligible":False,
            "limitations":["Native interval adaptation only; legacy topology change blocks the run.",
                           "Passive SSA history, prescribed coefficients, no phase-surface-area source model.",
                           "Segmented control and continuous references must be compared before claiming improvement."]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",choices=("CONTROL_17","DYNAMIC_68","SEEDED_CONTROL_51","SEEDED_DYNAMIC_68"),required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();out=run(a.case);out["sha256_receipt"]=digest(out)
    with a.out.open("x",encoding="utf-8") as f:json.dump(out,f,allow_nan=False);f.write("\n")
    print(json.dumps({"case":a.case,"status":out["result"]["status"],"comparisons":out["comparisons"],
                      "steps":out["result"]["hydraulic_substeps"],"receipt":out["sha256_receipt"]},sort_keys=True))
