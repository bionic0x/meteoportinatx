"""Experimental capped thermal Richardson proxy; not a calibrated closure."""
import math

from geo05_grandvalira_turbulence import stability_factor
from geo05_grandvalira_turbulent_interval import turbulent


def exchange(t, td, p, u10, ts, coefficient, *, ri_cap, wind_floor, z0=.001):
    """Reuse neutral exchange and existing bounded stability factor.

    Wind floor is an explicitly hypothetical effective U10, used consistently
    for both the Ri proxy and flux. No extrapolation on unstable side.
    The returned vapor mass rate is passed to the existing phase-aware bucket;
    do not use the neutral sublimation heat as a wet-snow latent heat.
    """
    vals=(t,td,p,u10,ts,coefficient,ri_cap,wind_floor,z0)
    if not all(type(v) in (int,float) and math.isfinite(v) for v in vals):
        raise ValueError("nonfinite or missing stability input")
    if not 0<=ri_cap<=.2 or not 0<=wind_floor<=.5 or not 0<z0<.1:
        raise ValueError("outside experimental parameter domain")
    # Validate the original atmosphere and coefficient before applying a floor.
    turbulent(t,td,p,u10,ts,coefficient)
    u=max(u10,wind_floor)
    u2=u*math.log(2/z0)/math.log(10/z0)
    ri=9.80665*2*(t-ts)/((t+273.15)*u2*u2) if u2>=.1 else None
    d={"operational":False,"calibrated":False,"native_u10_ms":u10,
       "effective_u10_ms":u,"effective_u2_ms":u2,"wind_floor_applied":u>u10,
       "thermal_bulk_ri_proxy":ri,"ri_cap":ri_cap,"wind_floor_u10_ms":wind_floor,
       "roughness_m":z0,"ri_used":None,"stable_cap_applied":False,
       "factor":None,"effective_coefficient":None,
       "sensible_w_m2":None,"vapor_mass_kg_m2_s":None}
    if ri is None:
        if t<ts:
            return dict(d,status="UNSUPPORTED_CALM_UNSTABLE")
        used=ri_cap if t>ts else 0.
        d["stable_cap_applied"]=t>ts
        regime="CALM_STABLE_ASSUMPTION" if t>ts else "CALM_NEUTRAL_ASSUMPTION"
    elif ri<-.2:
        return dict(d,status="UNSUPPORTED_UNSTABLE_RI")
    else:
        used=min(ri,ri_cap) if ri>=0 else ri
        d["stable_cap_applied"]=ri>ri_cap
        regime="STABLE_CAPPED" if d["stable_cap_applied"] else "IN_DOMAIN"
    factor=stability_factor(used)
    if factor is None:
        raise ArithmeticError("bounded factor unexpectedly unavailable")
    c=coefficient*factor
    d.update(ri_used=used,factor=factor,regime=regime,effective_coefficient=c)
    if c>.02:
        return dict(d,status="UNSUPPORTED_EFFECTIVE_COEFFICIENT")
    h,_,mass=turbulent(t,td,p,u,ts,c)
    return dict(d,status="CONDITIONAL",sensible_w_m2=h,vapor_mass_kg_m2_s=mass)
