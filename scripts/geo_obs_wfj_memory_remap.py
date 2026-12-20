"""Conservative transfer of SSA and scanning history for accepted mesh events.

This is an isolated shadow adapter, not an accepted-step H11 runtime hook.
"""
import math
from alp_h11_layer_enthalpy import diagnose, geometry
from geo_obs_wfj_dynamic_mesh import adapt_accepted

MEMORY_FIELDS={"ssa_m2_kg","previous_se","wetting_weight"}


def validate_memory(memory, layers):
    if len(memory)!=len(layers):
        raise ValueError("one memory record per layer required")
    geometry(layers)
    for row in memory:
        if set(row)!=MEMORY_FIELDS:
            raise ValueError("unsupported memory schema")
        if not all(type(v) in (float,int) and math.isfinite(v) for v in row.values()):
            raise ValueError("finite memory required")
        if not (row["ssa_m2_kg"]>0 and 0<=row["previous_se"]<=1 and 0<=row["wetting_weight"]<=1):
            raise ValueError("memory domain")


def moments(layers, memory):
    """SSA times ice mass is ice surface area, not SSA times wet mass.

    Ice-mass-weighted scanning moments are remap diagnostics only, not
    physical conservation laws for hysteresis during transport.
    """
    ice=[diagnose(x)["ice_kg_m2"] for x in layers]
    return {"ice_kg_m2":math.fsum(ice),
            "liquid_kg_m2":math.fsum(diagnose(x)["liquid_kg_m2"] for x in layers),
            **{k:math.fsum(m*r[k] for m,r in zip(ice,memory)) for k in MEMORY_FIELDS}}


def remap_accepted(layers, lineage, memory, **controls):
    """Split copies intensive memory; merge only identical sibling histories.

    No averaging of different reversal histories or SSA. No new flux, aging,
    clock advancement, permeability fit, or cross-native-interface remap.
    """
    validate_memory(memory,layers)
    before=moments(layers,memory)
    plan=adapt_accepted(layers,lineage,**controls)
    out=[dict(x) for x in memory]
    event=plan["event"]
    kind=event["kind"]
    if kind=="SPLIT_GRADIENT_CELL":
        i=event["index"]
        out[i:i+1]=[dict(out[i]),dict(out[i])]
    elif kind=="MERGE_HOMOGENEOUS_SIBLINGS":
        i=event["index"]
        if out[i]!=out[i+1]:
            return {"layers":[dict(x) for x in layers],"lineage":list(lineage),
                    "memory":out,"event":{"kind":"MERGE_BLOCKED_DISTINCT_MEMORY","index":i},
                    "memory_closure":{k:0. for k in before},
                    "mesh_closure":{k:0. for k in plan["closure"]},
                    "time_advanced_seconds":0,"runtime_coupled":False,
                    "physical_validation":False,"operational":False,"ledger_eligible":False}
        out[i:i+2]=[dict(out[i])]
    elif kind!="UNCHANGED":
        raise ValueError("unsupported mesh event")
    validate_memory(out,plan["layers"])
    after=moments(plan["layers"],out)
    closure={k:after[k]-before[k] for k in before}
    if any(not math.isfinite(v) or abs(v)>max(1e-10,1e-12*abs(before[k])) for k,v in closure.items()):
        raise ArithmeticError("memory remap closure")
    return {"layers":plan["layers"],"lineage":plan["lineage"],"memory":out,
            "event":event,"memory_closure":closure,"mesh_closure":plan["closure"],
            "time_advanced_seconds":0,"runtime_coupled":False,
            "physical_validation":False,"operational":False,"ledger_eligible":False}
