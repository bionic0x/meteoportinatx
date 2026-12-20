"""Research-only narrow-band linear wave propagation over parallel depth contours."""
import math

G = 9.81
RHO = 1025.0


def finite_number(x):
    return isinstance(x, (float, int)) and not isinstance(x, bool) and math.isfinite(x)


def dispersion(period_s, depth_m):
    """Solve omega^2=g*k*tanh(k*d) by bounded bisection in dimensionless kd."""
    if (not finite_number(period_s) or not 1 <= period_s <= 30
            or not finite_number(depth_m) or not 0.1 <= depth_m <= 6000):
        raise ValueError("outside declared period/depth domain")
    omega = 2 * math.pi / period_s
    y = omega ** 2 * depth_m / G
    lo, hi = 0.0, y + math.sqrt(y) + 1
    for _ in range(80):
        q = (lo + hi) / 2
        if q * math.tanh(q) < y:
            lo = q
        else:
            hi = q
    q = (lo + hi) / 2
    k = q / depth_m
    c = omega / k
    # Stable deep-water limit; no sinh overflow for large kd.
    ratio = 2 * q / math.sinh(2 * q) if q < 350 else 0.0
    cg = c * (1 + ratio) / 2
    return {"k_rad_m": k, "kd": q, "wavelength_m": 2 * math.pi / k,
            "phase_speed_m_s": c, "group_speed_m_s": cg,
            "relative_dispersion_residual": abs(G*k*math.tanh(q)-omega**2)/omega**2}


def propagate(hs_m, representative_period_s, depth_profile_m, incidence_deg,
              *, period_kind, parallel_contours_confirmed=False):
    """Idealized narrow-band Hs envelope, no breaking/dissipation/turning model.

    Incidence is signed propagation angle relative to the shoreward normal.
    Each depth is ordered along a hypothetical shoreward transect. Flux normal
    to straight parallel contours is conserved before any exclusion. Caller
    confirmation describes geometry, not independent evidence. A characteristic
    period approximates the spectrum; Te, Tp and Tm are not interchangeable.
    """
    out = {"status": "UNKNOWN", "reason": None, "rows": [],
           "support": "IDEALIZED_PARALLEL_CONTOURS_NOT_COVE",
           "ledger_eligible": False, "operational": False}
    if not parallel_contours_confirmed:
        out["reason"] = "PARALLEL_CONTOURS_NOT_CONFIRMED"
        return out
    if period_kind != "representative_narrowband":
        out["reason"] = "EXPLICIT_NARROWBAND_ASSUMPTION_REQUIRED"
        return out
    if (not finite_number(hs_m) or not 0 <= hs_m <= 30
            or not finite_number(incidence_deg) or not -85 <= incidence_deg <= 85
            or not isinstance(depth_profile_m, (list, tuple))
            or not 2 <= len(depth_profile_m) <= 1000):
        out["reason"] = "INVALID_BOUNDARY_OR_PROFILE"
        return out
    try:
        states = [dispersion(representative_period_s, d) for d in depth_profile_m]
    except ValueError:
        out["reason"] = "INVALID_PERIOD_OR_DEPTH"
        return out
    a0 = math.radians(incidence_deg)
    c0 = states[0]["phase_speed_m_s"]
    cg0 = states[0]["group_speed_m_s"]
    flux0 = RHO * G * hs_m**2 / 16 * cg0 * math.cos(a0) / 1000
    out["boundary_normal_flux_kw_m"] = flux0
    blocked = None
    for d, s in zip(depth_profile_m, states):
        row = {"depth_m": d, **s, "angle_deg": None, "hs_m": None,
               "shoaling_coefficient": None, "refraction_coefficient": None,
               "normal_flux_kw_m": None, "flux_residual_kw_m": None,
               "status": "UNKNOWN", "reason": blocked}
        out["rows"].append(row)
        if blocked:
            continue
        sin_a = s["phase_speed_m_s"] / c0 * math.sin(a0)
        if abs(sin_a) >= 1:
            blocked = row["reason"] = "TURNING_OR_GRAZING_LIMIT"
            continue
        a = math.asin(sin_a)
        if math.cos(a) < 0.087:
            blocked = row["reason"] = "GRAZING_LIMIT"
            continue
        ks = math.sqrt(cg0 / s["group_speed_m_s"])
        kr = math.sqrt(math.cos(a0) / math.cos(a))
        h = hs_m * ks * kr
        # Conservative heuristic gates, NOT a calibrated random-wave breaker law.
        # Miche limit for regular waves; Hs proxy only, not a local safety threshold.
        miche = 0.142 * s["wavelength_m"] * math.tanh(s["kd"])
        if h >= min(0.78*d, miche) and h > 0:
            blocked = row["reason"] = "POTENTIAL_BREAKING_LINEAR_MODEL_INVALID"
            continue
        if h / d > 0.2 or h / s["wavelength_m"] > 0.05:
            blocked = row["reason"] = "SMALL_AMPLITUDE_SCREEN_FAILED"
            continue
        flux = RHO * G * h**2 / 16 * s["group_speed_m_s"] * math.cos(a) / 1000
        row.update(angle_deg=math.degrees(a), hs_m=h, shoaling_coefficient=ks,
                   refraction_coefficient=kr, normal_flux_kw_m=flux,
                   flux_residual_kw_m=flux-flux0, status="DIAGNOSTIC", reason=None)
    out["status"] = "PARTIAL" if blocked and any(r["status"] == "DIAGNOSTIC" for r in out["rows"]) else (
        "UNKNOWN" if blocked else "DIAGNOSTIC")
    out["reason"] = blocked or "LINEAR_NARROWBAND_IDEALIZATION"
    return out
