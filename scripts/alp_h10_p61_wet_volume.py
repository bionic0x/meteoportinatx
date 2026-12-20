"""H10-P6.1: conditional, one-way bulk-volume evolution, not calibrated.
Prescribed mass events; no prediction of melt, drainage, vapor or enthalpy.
All masses kg/m2; depths m; time h. Each event occurs at step start.
"""
import math
from geo05_snow_density_volume import ICE_DENSITY

WATER_DENSITY = 1000.
TOL = 1e-10


def finite(*values):
    return all(type(x) in (float, int) and math.isfinite(x) for x in values)


def advance(ice, liquid, depth, *, natural, produced, rain, melt, refreeze,
            sublimation, drain, natural_density, produced_density,
            target_ice_density, compaction_h, dt_h):
    """Fixed bulk geometry during phase exchange, additive solid deposition.
    Liquid occupies pore volume. Prescribed settlement relaxes only excess
    bulk volume above max(ice/rho_target, material volume).
    No instantaneous collapse on melt/sublimation, no hydraulic feedback,
    no compaction-driven expulsion. Unsupported geometry returns UNKNOWN.
    """
    if not finite(ice, liquid, depth, natural, produced, rain, melt, refreeze,
                  sublimation, drain, natural_density, produced_density,
                  target_ice_density, compaction_h, dt_h):
        raise ValueError("nonfinite or missing input")
    if not (ice > 0 and liquid >= 0 and depth > 0
            and min(natural, produced, rain, melt, refreeze, sublimation, drain) >= 0
            and 0 < natural_density <= ICE_DENSITY
            and 0 < produced_density <= ICE_DENSITY
            and 0 < target_ice_density <= ICE_DENSITY
            and 0 <= compaction_h <= 10 and 0 < dt_h <= 24):
        raise ValueError("invalid physical scenario")
    if depth + TOL < ice / ICE_DENSITY + liquid / WATER_DENSITY:
        raise ValueError("initial material exceeds bulk volume")
    def unknown(reason):
        return {"status": reason, "advanced_hours": 0., "ice": None,
                "liquid": None, "depth_m": None, "bulk_density_kg_m3": None}
    # Explicit event sequence: solid/rain deposition, melt, refreeze,
    # sublimation, drain, then settlement. No inference from net SWE.
    i = ice + natural + produced
    w = liquid + rain
    added_depth = natural / natural_density + produced / produced_density
    free_depth = depth + added_depth
    if melt > i:
        raise ValueError("melt exceeds available ice")
    i -= melt
    w += melt
    if refreeze > w:
        raise ValueError("refreeze exceeds available water")
    i += refreeze
    w -= refreeze
    if sublimation > i or drain > w:
        raise ValueError("ablation exceeds available phase mass")
    i -= sublimation
    w -= drain
    if i <= 0:
        return unknown("UNKNOWN_NO_SOLID_FRAMEWORK")
    material = i / ICE_DENSITY + w / WATER_DENSITY
    if material > free_depth + TOL:
        return unknown("UNKNOWN_PORE_CAPACITY_EXCEEDED")
    # Target is a conditional density of the ice framework, not wet bulk.
    floor = max(i / target_ice_density, material)
    excess = max(0., free_depth - floor)
    settlement = excess * (-math.expm1(-compaction_h * dt_h))
    final_depth = free_depth - settlement
    total = i + w
    mass_residual = total - math.fsum((ice, liquid, natural, produced, rain,
                                      -sublimation, -drain))
    volume_residual = math.fsum((depth, added_depth, -settlement, -final_depth))
    air = final_depth - material
    if (not finite(final_depth, total, air, mass_residual, volume_residual)
            or final_depth <= 0 or air < -TOL
            or abs(mass_residual) > 1e-8 or abs(volume_residual) > TOL):
        raise ArithmeticError("phase mass or bulk geometry closure failed")
    return {"status": "CONDITIONAL_WET_VOLUME", "advanced_hours": dt_h,
            "ice": i, "liquid": w, "swe_mm": total, "depth_m": final_depth,
            "bulk_density_kg_m3": total / final_depth,
            "ice_framework_density_kg_m3": i / final_depth,
            "material_depth_m": material, "air_depth_m": max(0., air),
            "air_fraction": max(0., air) / final_depth,
            "added_solid_bulk_depth_m": added_depth,
            "settlement_m": settlement, "mass_residual_kg_m2": mass_residual,
            "volume_residual_m": volume_residual,
            "actual_depth_m": None, "calibrated": False, "operational": False}
