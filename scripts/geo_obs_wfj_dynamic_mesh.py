"""Conservative accepted-step remeshing prototype; no H11 runtime coupling."""
import math
from alp_h11_layer_enthalpy import diagnose, geometry

FIELDS={"depth_m","mass_kg_m2","enthalpy_j_m2","conductivity_w_m_k"}
EXTENSIVE=("depth_m","mass_kg_m2","enthalpy_j_m2")


def totals(layers):
    return {**{k:math.fsum(x[k] for x in layers) for k in EXTENSIVE},
            "series_resistance":math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in layers)}


def intensive(layer):
    d=diagnose(layer)
    return (layer["mass_kg_m2"]/layer["depth_m"],layer["enthalpy_j_m2"]/layer["mass_kg_m2"],
            layer["conductivity_w_m_k"],d["temperature_c"],d["liquid_kg_m2"]/layer["mass_kg_m2"])


def adapt_accepted(layers, lineage, *, accepted, max_layers, min_depth_m,
                   split_indicator, merge_indicator):
    """At most one operation at an accepted step; deterministic ties.

    Lineage is a unique binary subdivision path rooted at a native-layer ID.
    Only exact thermodynamically homogeneous sibling cells may merge.
    Untagged snow only; SSA, hysteresis, soil, pond, clocks and solver
    checkpoints require separate remapping contracts before runtime coupling.
    """
    if type(accepted) is not bool or not accepted:
        raise ValueError("unaccepted state cannot be remeshed")
    if type(max_layers) is not int or not len(layers)<=max_layers<=100:
        raise ValueError("layer budget")
    if not all(type(v) in (float,int) and math.isfinite(v) for v in (min_depth_m,split_indicator,merge_indicator)):
        raise ValueError("finite controls")
    if not (min_depth_m>0 and 0<=merge_indicator<split_indicator):
        raise ValueError("adaptation controls")
    if len(lineage)!=len(layers) or any(set(x)!=FIELDS for x in layers):
        raise ValueError("unsupported state fields")
    if any(not isinstance(q,tuple) or not q or type(q[0]) is not int or q[0]<0
           or any(type(k) is not int or k not in (0,1) for k in q[1:]) for q in lineage):
        raise ValueError("lineage domain")
    if sorted(lineage)!=list(lineage) or len(set(lineage))!=len(lineage):
        raise ValueError("unordered or duplicate lineage")
    for a,b in zip(lineage,lineage[1:]):
        if b[:len(a)]==a:
            raise ValueError("overlapping lineage")
    geometry(layers)
    old=totals(layers)
    vals=[intensive(x) for x in layers]
    grad=[abs(a[3]-b[3])+100*abs(a[4]-b[4]) for a,b in zip(vals,vals[1:])]
    monitor=[max(grad[max(0,i-1):i+1],default=0.) for i in range(len(layers))]
    out=[dict(x) for x in layers];ids=list(lineage);event={"kind":"UNCHANGED"}
    # Coarsening is deliberately strict: homogeneous adjacent siblings only.
    for i,(a,b) in enumerate(zip(ids,ids[1:])):
        if len(a)>1 and a[:-1]==b[:-1] and a[-1]==0 and b[-1]==1 and vals[i]==vals[i+1] and max(monitor[i:i+2])<=merge_indicator:
            x,y=out[i:i+2]
            merged={k:math.fsum((x[k],y[k])) for k in EXTENSIVE}
            merged["conductivity_w_m_k"]=x["conductivity_w_m_k"]
            geometry([merged])
            out[i:i+2]=[merged];ids[i:i+2]=[a[:-1]]
            event={"kind":"MERGE_HOMOGENEOUS_SIBLINGS","index":i}
            break
    if event["kind"]=="UNCHANGED" and len(out)<max_layers:
        eligible=[i for i,x in enumerate(out) if x["depth_m"]/2>=min_depth_m and monitor[i]>=split_indicator]
        if eligible:
            i=max(eligible,key=lambda j:(monitor[j],out[j]["depth_m"],-j))
            x=out[i];a=ids[i]
            child={**x,**{k:x[k]/2 for k in EXTENSIVE}}
            out[i:i+1]=[dict(child),dict(child)];ids[i:i+1]=[a+(0,),a+(1,)]
            event={"kind":"SPLIT_GRADIENT_CELL","index":i,"indicator":monitor[i]}
    geometry(out)
    new=totals(out);closure={k:new[k]-old[k] for k in old}
    limits={"depth_m":1e-10,"mass_kg_m2":1e-8,"enthalpy_j_m2":1e-7,"series_resistance":1e-10}
    if any(abs(v)>limits[k] for k,v in closure.items()):
        raise ArithmeticError("remesh conservation")
    return {"layers":out,"lineage":ids,"event":event,"closure":closure,
            "accepted_input":True,"time_advanced_seconds":0,"runtime_coupled":False,
            "physical_validation":False,"operational":False,"ledger_eligible":False}
