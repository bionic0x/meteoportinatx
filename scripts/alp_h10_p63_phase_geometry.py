"""H10-P6.3 one-way geometry adapter for the H10-phase-steps/1 trace.

No atmospheric feedback, no observed depth, no calibrated compaction.
Positive ice-vapor deposition requires an explicit bulk density hypothesis.
Liquid technical deposition and signed liquid vapor occupy existing pores.
"""
import math
from alp_h10_p61_wet_volume import advance, finite, ICE_DENSITY, WATER_DENSITY, TOL

PHASE_KEYS = ("ice_before", "liquid_before", "natural_ice", "produced_ice",
              "produced_liquid", "mix_refreeze", "vapor_ice", "vapor_liquid",
              "rain", "melt", "refreeze", "drain", "ice_after", "liquid_after",
              "ice_residual", "liquid_residual")
MASS_TOL = 1e-8


def close(a, b):
    return abs(a-b) <= MASS_TOL


def step(row, depth, *, natural_density, produced_density, vapor_ice_density,
         target_ice_density, compaction_h):
    """Apply the exact ordered phase ledger, then the P6.1 settlement law.

    The state at the end of the mass events must fit the bulk volume.
    Intermediate volume excursions inside a thermodynamic substep are not
    resolved. Geometry does not modify any recorded phase mass.
    """
    if not isinstance(row, dict) or not finite(*(row.get(k) for k in PHASE_KEYS)):
        raise ValueError("incomplete or nonfinite phase row")
    t0, t1 = row.get("start_seconds"), row.get("end_seconds")
    if type(t0) is not int or type(t1) is not int or t0 < 0 or t1-t0 not in (120, 300):
        raise ValueError("unsupported phase timing")
    if not finite(depth, natural_density, produced_density, vapor_ice_density,
                  target_ice_density, compaction_h) or not (
            depth>0 and all(0<x<=ICE_DENSITY for x in
                            (natural_density,produced_density,vapor_ice_density,target_ice_density))
            and 0<=compaction_h<=10):
        raise ValueError("invalid geometry parameters")
    nonnegative = set(PHASE_KEYS)-{"vapor_ice","vapor_liquid","ice_residual","liquid_residual"}
    if any(row[k]<0 for k in nonnegative) or row["ice_before"]<=0 or row["ice_after"]<=0:
        raise ValueError("unsupported phase mass")
    if max(abs(row["ice_residual"]),abs(row["liquid_residual"]))>MASS_TOL:
        raise ValueError("source phase closure failed")
    i,w=row["ice_before"],row["liquid_before"]
    if i/ICE_DENSITY+w/WATER_DENSITY>depth+TOL:
        raise ValueError("initial material exceeds bulk volume")
    def check(i,w):
        if i<=0 or w < -MASS_TOL:
            raise ValueError("ordered phase ledger exceeds available mass")
    i+=row["natural_ice"]+row["produced_ice"]
    w+=row["produced_liquid"]
    i+=row["mix_refreeze"]
    w-=row["mix_refreeze"]
    check(i,w)
    i+=row["vapor_ice"]
    w+=row["vapor_liquid"]
    check(i,w)
    w+=row["rain"]
    i+=row["refreeze"]-row["melt"]
    w+=row["melt"]-row["refreeze"]
    check(i,w)
    w-=row["drain"]
    check(i,w)
    if not close(i,row["ice_after"]) or not close(w,row["liquid_after"]):
        raise ValueError("independent phase endpoints differ")
    # Use authoritative endpoint phases, already checked to mass tolerance.
    i,w=row["ice_after"],row["liquid_after"]
    added=(row["natural_ice"]/natural_density
           +row["produced_ice"]/produced_density
           +max(0.,row["vapor_ice"])/vapor_ice_density)
    free=depth+added
    if i/ICE_DENSITY+w/WATER_DENSITY>free+TOL:
        return {"status":"UNKNOWN_PORE_CAPACITY_EXCEEDED","depth_m":None,
                "advanced_seconds":0,"start_seconds":t0,"end_seconds":t0}
    out=advance(i,w,free,natural=0.,produced=0.,rain=0.,melt=0.,
                refreeze=0.,sublimation=0.,drain=0.,
                natural_density=natural_density,produced_density=produced_density,
                target_ice_density=target_ice_density,compaction_h=compaction_h,
                dt_h=(t1-t0)/3600.)
    if out["status"]!="CONDITIONAL_WET_VOLUME":
        raise ArithmeticError("settlement kernel rejected checked state")
    mass=math.fsum((row["ice_before"],row["liquid_before"],row["natural_ice"],
                    row["produced_ice"],row["produced_liquid"],row["vapor_ice"],
                    row["vapor_liquid"],row["rain"],-row["drain"]))
    residual=i+w-mass
    vr=math.fsum((depth,added,-out["settlement_m"],-out["depth_m"]))
    if abs(residual)>2*MASS_TOL or abs(vr)>TOL:
        raise ArithmeticError("geometry transfer closure failed")
    return {**out,"start_seconds":t0,"end_seconds":t1,"advanced_seconds":t1-t0,
            "added_solid_bulk_depth_m":added,"mass_residual_kg_m2":residual,
            "volume_residual_m":vr}


def replay(source, *, initial_depth, **parameters):
    """Consume only a contiguous trace; stop geometry independently on UNKNOWN."""
    if (not isinstance(source,dict) or source.get("phase_steps_schema")!="h10-phase-steps/1"
            or not isinstance(source.get("phase_steps"),list)
            or not finite(initial_depth) or initial_depth<=0
            or type(source.get("dt_seconds")) is not int
            or source["dt_seconds"] not in (120,300)
            or type(source.get("elapsed_seconds")) is not int
            or source["elapsed_seconds"]<0
            or type(source.get("complete")) is not bool):
        raise ValueError("invalid trace envelope")
    rows=source["phase_steps"]
    dt=source["dt_seconds"]
    if len(rows)*dt!=source["elapsed_seconds"] or (
            source["complete"] and source["elapsed_seconds"]!=72*3600):
        raise ValueError("trace coverage differs")
    for j,row in enumerate(rows):
        if (row.get("start_seconds")!=j*dt or row.get("end_seconds")!=(j+1)*dt
                or (j and (row.get("ice_before")!=rows[j-1].get("ice_after")
                           or row.get("liquid_before")!=rows[j-1].get("liquid_after")))):
            raise ValueError("noncontiguous phase trace")
    depth=initial_depth
    history=[]
    for row in rows:
        result=step(row,depth,**parameters)
        if result["status"]!="CONDITIONAL_WET_VOLUME":
            return {"status":result["status"],"complete":False,
                    "elapsed_seconds":row["start_seconds"],"final_depth_m":None,
                    "history":history,"actual_depth_m":None,"operational":False}
        history.append(result)
        depth=result["depth_m"]
    complete=source["complete"]
    return {"status":"CONDITIONAL_COMPLETE" if complete else "PARTIAL_SOURCE",
            "complete":complete,"elapsed_seconds":source["elapsed_seconds"],
            "final_depth_m":depth if complete else None,"history":history,
            "actual_depth_m":None,"operational":False,"calibrated":False}
