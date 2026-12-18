"""RC1.5 strict interval conversions; no inferred precipitation phase."""
import math
from datetime import timedelta
from alp_validation import stamp


def nonnegative(x):
    return type(x) in (float,int) and math.isfinite(x) and x>=0


def solid_swe(value, unit, *, density_kg_m3=None):
    """Return solid water equivalent kg/m2; depth needs explicit density."""
    if not nonnegative(value):
        raise ValueError("invalid solid precipitation")
    if unit in ("kg/m2","mm_SWE"):
        if density_kg_m3 is not None:
            raise ValueError("density irrelevant to mass input")
        return value
    if unit=="cm_snow":
        if not nonnegative(density_kg_m3) or not 0<density_kg_m3<=917:
            raise ValueError("explicit fresh snow density required")
        return value*density_kg_m3/100
    raise ValueError("ambiguous solid precipitation unit")


def partition(total, solid, liquid, tolerance=0.01):
    """Reject unexplained phase residual; never assume rain excludes showers."""
    if not all(nonnegative(x) for x in (total,solid,liquid,tolerance)) or tolerance>0.1:
        raise ValueError("invalid phase amounts")
    if abs(total-solid-liquid)>tolerance+1e-12:
        raise ValueError("precipitation phase balance mismatch")
    return {"solid_kg_m2":solid,"rain_kg_m2":liquid,
            "phase_residual_kg_m2":total-solid-liquid}


def hourly_flux(previous,current):
    """Convert same-cycle cumulative downward energy J/m2 to hourly W/m2."""
    for r in (previous,current):
        if r.get("unit")!="J/m2" or r.get("statistic")!="cumulative_since_cycle":
            raise ValueError("unsupported radiation statistic")
        if not nonnegative(r.get("value")):
            raise ValueError("invalid downward energy")
        for key in ("model","point_id","variable","cycle_at"):
            if not isinstance(r.get(key),str) or not r[key]:
                raise ValueError("missing provenance")
        if r["variable"] not in ("downward_shortwave","downward_longwave"):
            raise ValueError("unsupported radiation component")
        if stamp(r["valid_at"])<stamp(r["cycle_at"]):
            raise ValueError("validity before cycle")
    if any(previous[k]!=current[k] for k in ("model","point_id","variable","cycle_at")):
        raise ValueError("mixed cycle or identity")
    if stamp(current["valid_at"])-stamp(previous["valid_at"])!=timedelta(hours=1):
        raise ValueError("non-hourly accumulation interval")
    delta=current["value"]-previous["value"]
    if delta<0:
        raise ValueError("accumulation reset or invalid downward energy")
    return delta/3600
