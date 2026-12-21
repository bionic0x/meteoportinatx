"""Opt-in numerical surface-cell coarsening at a diagnosed ice-depletion event."""
import math
from alp_h11_layer_enthalpy import diagnose, geometry, LF

FIELDS={"depth_m","mass_kg_m2","enthalpy_j_m2","conductivity_w_m_k"}
REASON="Depleted ice outside model scope"


def recover_surface(layers, failure):
    """Return a conservative pretrial coarsening, or None without mutating state.

    Only an actual, isolated top-cell thermal phase rejection admits this
    remap. Tagged material, other failures and last-layer depletion remain
    unsupported. This is numerical homogenization, not an all-liquid phase,
    pore-collapse law, new permeability, or accepted time step.
    """
    if failure.get("status")!="UNKNOWN_OUTSIDE_PHASE_DOMAIN" or failure.get("reason")!=REASON or len(layers)<2:
        return None
    invalid=failure.get("invalid_layers")
    if not isinstance(invalid,list) or len(invalid)!=1:
        return None
    item=invalid[0]
    state=item.get("state",{})
    if item.get("index")!=0 or item.get("reason")!=REASON or set(state)!=FIELDS:
        return None
    if not all(math.isfinite(x) for x in state.values()) or state["mass_kg_m2"]<=0 or state["enthalpy_j_m2"]<LF*state["mass_kg_m2"]:
        return None
    if any(set(layer)!=FIELDS for layer in layers):
        return None
    a,b=layers[:2]
    try:
        geometry(layers)
        if diagnose(b)["ice_kg_m2"]<=0:
            return None
        depth=a["depth_m"]+b["depth_m"]
        resistance=math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in (a,b))
        merged={"depth_m":depth,"mass_kg_m2":math.fsum(x["mass_kg_m2"] for x in (a,b)),
                "enthalpy_j_m2":math.fsum(x["enthalpy_j_m2"] for x in (a,b)),
                "conductivity_w_m_k":depth/resistance}
        out=[merged,*[dict(x) for x in layers[2:]]]
        geometry(out)
    except ValueError:
        return None
    closure={k:math.fsum(x[k] for x in out)-math.fsum(x[k] for x in layers)
             for k in ("mass_kg_m2","enthalpy_j_m2","depth_m")}
    closure["series_resistance_m2_k_w"]=math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in out)-math.fsum(x["depth_m"]/x["conductivity_w_m_k"] for x in layers)
    if abs(closure["mass_kg_m2"])>1e-10 or abs(closure["enthalpy_j_m2"])>1e-7 or abs(closure["depth_m"])>1e-12 or abs(closure["series_resistance_m2_k_w"])>1e-10:
        raise ArithmeticError("phase-event coarsening conservation")
    return out,{"kind":"OPT_IN_SURFACE_ICE_DEPLETION_COARSENING","reason":REASON,
                "pretrial_top":dict(a),"pretrial_neighbor":dict(b),
                "rejected_trial_top":dict(state),"merged":merged,
                "closure":closure,"rejected_step_consumed":False}
