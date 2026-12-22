"""Research-only H10 bulk-to-skin observation operator, no state feedback."""
import math

from alp_surface_energy import SIGMA, finite
from geo05_grandvalira_turbulent_interval import turbulent

# Frozen sensitivity hypotheses, not estimated from WFJ errors.
CONDUCTANCE = (1.0, 2.0, 4.0)


def skin(bulk_c, met, sw, lw, conductance, *, albedo=0.8):
    """Dry-ice, zero-storage skin against a prescribed bulk reservoir.

    Conductance W m-2 K-1 represents unresolved near-surface resistance.
    Positive excess at 0 C is a phase-limit diagnostic, not simulated melt.
    No data assimilation, no wet-vapor claim, no change to H10 prognostic flux.
    """
    if (not all(finite(v) for v in (bulk_c, sw, lw, conductance, albedo))
            or not -50 <= bulk_c <= 0 or min(sw, lw) < 0
            or not 0 < conductance <= 100 or not 0 <= albedo <= 1):
        raise ValueError("unsupported diagnostic state")

    def residual(ts):
        h, le, _ = turbulent(met["air_c"], met["dewpoint_c"],
                              met["pressure_hpa"], met["wind_ms"], ts, 0.002)
        net = (1-albedo)*sw + 0.99*(lw-SIGMA*(ts+273.15)**4) + h + le
        return net-conductance*(ts-bulk_c)

    zero = residual(0.0)
    if zero >= 0:
        return {"status": "PHASE_LIMIT", "skin_c": 0.0,
                "potential_excess_w_m2": zero, "residual_w_m2": 0.0,
                "operational": False}
    lo, hi = -50.0, 0.0
    if residual(lo) < 0:
        return {"status": "UNKNOWN_ROOT_OUTSIDE_DOMAIN", "skin_c": None,
                "potential_excess_w_m2": None, "residual_w_m2": None,
                "operational": False}
    for _ in range(48):
        mid = (lo+hi)/2
        if residual(mid) > 0:
            lo = mid
        else:
            hi = mid
    ts = (lo+hi)/2
    error = residual(ts)
    if abs(error) > 1e-7:
        raise ArithmeticError("skin balance")
    return {"status": "DRY_SKIN_ROOT", "skin_c": ts,
            "potential_excess_w_m2": 0.0, "residual_w_m2": error,
            "operational": False}
