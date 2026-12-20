"""Research-only wave physics: no provider access, alarm, or cove prediction."""
import math

G = 9.81
RHO = 1025.0


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def diagnose(hs_m, period_s, period_kind, depth_m, direction_deg=None,
             direction_convention=None, shoreward_normal_deg=None):
    """Deep-water power and optional geometric incoming projection.

    Depth is a verified positive water depth, not elevation. Direction is geographic
    nautical FROM or TO. Shoreward normal is a hypothetical geographic TO bearing,
    not a verified transfer function. Te only, no substitution from peak/mean periods.
    """
    result = {"status": "UNKNOWN", "reason": None, "energy_kj_m2": None,
              "deep_water_power_kw_m": None, "incoming_projection_kw_m": None,
              "propagation_to_deg": None, "deep_water_criterion": None,
              "ledger_eligible": False, "operational": False,
              "support": "REGIONAL_IDEALIZED_NOT_COVE"}
    if not _number(hs_m) or hs_m < 0:
        result["reason"] = "INVALID_HS"
        return result
    result["energy_kj_m2"] = RHO * G * hs_m ** 2 / 16000
    if period_kind != "energy" or not _number(period_s) or period_s <= 0:
        result["reason"] = "ENERGY_PERIOD_REQUIRED"
        return result
    if not _number(depth_m) or depth_m <= 0:
        result["reason"] = "VERIFIED_DEPTH_REQUIRED"
        return result
    wavelength = G * period_s ** 2 / (2 * math.pi)
    result["deep_water_criterion"] = depth_m / wavelength >= 0.5
    if not result["deep_water_criterion"]:
        result["reason"] = "FINITE_DEPTH_SPECTRAL_TRANSFORMATION_REQUIRED"
        return result
    power = RHO * G ** 2 * hs_m ** 2 * period_s / (64 * math.pi * 1000)
    result.update(status="DIAGNOSTIC", reason="DEEP_WATER_IDEALIZATION",
                  deep_water_power_kw_m=power)
    if direction_convention not in ("from", "to") or not _number(direction_deg) or not 0 <= direction_deg <= 360:
        return result
    to = (direction_deg + (180 if direction_convention == "from" else 0)) % 360
    result["propagation_to_deg"] = to
    if _number(shoreward_normal_deg) and 0 <= shoreward_normal_deg <= 360:
        projected = math.cos(math.radians(to - shoreward_normal_deg))
        result["incoming_projection_kw_m"] = power * max(0.0, projected) if abs(projected) > 1e-12 else 0.0
    return result


def compare_same_support(rows):
    """Pair modeled Hs only on matching predeclared cell/time support.

    Each row: support_id, valid_at_utc, reference_support_id, reference_valid_at_utc,
    a_hs_m, b_hs_m. A and B are models, not truth. No interpolation or nearest cell.
    """
    seen = set()
    differences = []
    excluded = {"SUPPORT_MISMATCH": 0, "MISSING_OR_INVALID": 0}
    for row in rows:
        key = (row["support_id"], row["valid_at_utc"])
        if not all(isinstance(x, str) and x for x in key) or key in seen:
            raise ValueError("empty or duplicate support/time identity")
        seen.add(key)
        if key != (row["reference_support_id"], row["reference_valid_at_utc"]):
            excluded["SUPPORT_MISMATCH"] += 1
            continue
        a, b = row["a_hs_m"], row["b_hs_m"]
        if not _number(a) or not _number(b) or a < 0 or b < 0:
            excluded["MISSING_OR_INVALID"] += 1
            continue
        differences.append(a - b)
    n = len(differences)
    return {"quantity": "significant_wave_height", "units": "m",
            "comparison": "MODEL_AGREEMENT_NOT_INDEPENDENT_VALIDATION",
            "total": len(seen), "paired": n, "excluded": excluded,
            "mean_a_minus_b": math.fsum(differences) / n if n else None,
            "mean_absolute_difference": math.fsum(abs(x) for x in differences) / n if n else None,
            "rms_difference": math.sqrt(math.fsum(x*x for x in differences) / n) if n else None,
            "status": "DIAGNOSTIC" if n else "UNKNOWN", "ledger_eligible": False,
            "operational": False}
