"""H10.2 experimental bulk snow energy ledger; explicit forcing, no live claims."""
from dataclasses import dataclass
import math

LF = 334000.0  # J/kg
LS = 2834000.0
SIGMA = 5.670374419e-8
CI = 2100.0  # J/(kg K), constant-capacity approximation
MAX_BULK_COLD_K = 80.0  # experimental validity domain, not a universal bound


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


@dataclass(frozen=True)
class Pack:
    ice: float
    liquid: float
    cold: float  # positive energy deficit, J/m2


def check_cold_domain(ice, cold):
    if cold > ice*CI*MAX_BULK_COLD_K:
        raise ValueError("bulk cold deficit outside experimental temperature domain")


def step(pack, *, sw, lw, surface_c, albedo, sensible, latent, ground,
         rain_heat, vapor_kg, dt=3600, emissivity=0.99):
    """Existing hourly/subhourly contract; unchanged duration limit."""
    return _step(pack, sw=sw, lw=lw, surface_c=surface_c, albedo=albedo,
                 sensible=sensible, latent=latent, ground=ground, rain_heat=rain_heat,
                 vapor_kg=vapor_kg, dt=dt, emissivity=emissivity, max_dt=3600)


def step_native_interval(pack, *, sw, lw, surface_c, albedo, sensible, latent,
                         ground, rain_heat, vapor_kg, dt, emissivity=0.99):
    """Experimental interval-mean forcing with fixed prescribed surface state."""
    if dt not in (3600, 10800):
        raise ValueError("native interval must be one or three hours")
    return _step(pack, sw=sw, lw=lw, surface_c=surface_c, albedo=albedo,
                 sensible=sensible, latent=latent, ground=ground, rain_heat=rain_heat,
                 vapor_kg=vapor_kg, dt=dt, emissivity=emissivity, max_dt=10800)


def step_solid_vapor(pack, *, sw, lw, albedo, sensible, latent, ground,
                     vapor_kg, dt, emissivity=0.99):
    """Experimental dry-snow solid-vapor exchange at the bulk ice temperature.

    Signed mass crosses the boundary at ice sensible enthalpy CI*T_bulk.
    Surface equals bulk temperature by hypothesis. Liquid-vapor phase
    exchange and rain are outside this contract; no change to legacy APIs.
    """
    if not all(finite(v) for v in (pack.ice, pack.cold, pack.liquid, vapor_kg)) or pack.ice<=0:
        raise ValueError("invalid bulk ice state")
    if pack.liquid>0 and vapor_kg!=0:
        raise ValueError("wet-snow vapor phase not resolved")
    ts=-pack.cold/(pack.ice*CI)
    if not -50<=ts<=0:
        raise ValueError("bulk temperature outside solid-vapor sensitivity domain")
    return _step(pack, sw=sw, lw=lw, surface_c=ts, albedo=albedo,
                 sensible=sensible, latent=latent, ground=ground, rain_heat=0.,
                 vapor_kg=vapor_kg, dt=dt, emissivity=emissivity, max_dt=3600,
                 solid_enthalpy=True)


def _step(pack, *, sw, lw, surface_c, albedo, sensible, latent, ground,
          rain_heat, vapor_kg, dt, emissivity, max_dt, solid_enthalpy=False):
    """Fluxes W/m2 positive toward snow; vapor_kg signed deposition per step.

    No precipitation mass or compaction here. Rain heat is externally supplied;
    rain mass must be handled separately. Latent flux must match ice vapor mass.
    Explicit flux integration; no prognostic surface-temperature solver.
    """
    vals = (pack.ice, pack.liquid, pack.cold, sw, lw, surface_c, albedo,
            sensible, latent, ground, rain_heat, vapor_kg, dt, emissivity)
    if not all(finite(v) for v in vals):
        raise ValueError("missing or nonfinite forcing")
    if (min(pack.ice, pack.liquid, pack.cold, sw, lw) < 0
            or not -80 <= surface_c <= 0 or not 0 <= albedo <= 1
            or not 0 < emissivity <= 1 or not 0 < dt <= max_dt
            or (pack.cold > 0 and pack.liquid > 0)
            or (pack.ice == 0 and (pack.cold > 0 or pack.liquid > 0))):
        raise ValueError("invalid state or flux")
    check_cold_domain(pack.ice, pack.cold)
    if pack.cold > 0 and vapor_kg != 0 and not solid_enthalpy:
        raise ValueError("cold-pack vapor exchange requires explicit sensible enthalpy transport")
    if abs(latent*dt-vapor_kg*LS) > max(1e-5, abs(latent*dt)*1e-9):
        raise ValueError("inconsistent latent mass/energy")
    if pack.ice + vapor_kg < 0:
        raise ValueError("vapor loss exceeds available ice")
    if pack.ice == 0:
        raise ValueError("bare ground requires separate surface model")
    if solid_enthalpy and pack.ice+vapor_kg<=0:
        raise ValueError("solid reservoir exhausted by vapor exchange")
    outgoing = emissivity*SIGMA*(surface_c+273.15)**4
    terms = {"shortwave": (1-albedo)*sw, "longwave": emissivity*lw-outgoing,
             "sensible": sensible, "latent": latent, "ground": ground,
             "rain_heat": rain_heat}
    energy = sum(terms.values())*dt
    advected_enthalpy = -pack.cold/pack.ice*vapor_kg if solid_enthalpy else 0.
    ice, liquid, cold = pack.ice+vapor_kg, pack.liquid, pack.cold-advected_enthalpy
    melt = freeze = unused = 0.0
    if energy >= 0:
        warming = min(cold, energy)
        cold -= warming
        remaining = energy-warming
        melt = min(ice, remaining/LF)
        ice -= melt
        liquid += melt
        unused = remaining-melt*LF
    else:
        # Partial refreezing consumes all cooling at the phase boundary.
        # Subtracting freeze*LF after division can leave a spurious cold
        # deficit alongside liquid and make the next step reject this state.
        if -energy >= liquid*LF:
            freeze = liquid
            cold += -energy-liquid*LF
        else:
            freeze = min(liquid, -energy/LF)
        ice += freeze
        liquid -= freeze
    runoff = max(0.0, liquid-0.05*ice)
    liquid -= runoff
    if ice == 0 and cold > 0:
        # No snow heat reservoir remains: expose unmet negative flux.
        unused -= cold
        cold = 0.0
    check_cold_domain(ice, cold)
    mass_residual = pack.ice+pack.liquid+vapor_kg-ice-liquid-runoff
    residual = energy+advected_enthalpy-((pack.cold-cold)+(melt-freeze)*LF+unused)
    if abs(mass_residual)>1e-8 or abs(residual)>1e-5:
        raise ArithmeticError("ledger closure failed")
    return Pack(ice, liquid, cold), {
        "flux_w_m2": terms, "net_j_m2": energy, "melt_kg_m2": melt,
        "refreeze_kg_m2": freeze, "runoff_kg_m2": runoff,
        "vapor_kg_m2": vapor_kg, "unallocated_j_m2": unused,
        "mass_residual_kg_m2": mass_residual, "energy_residual_j_m2": residual,
        **({"solid_mass_enthalpy_j_m2":advected_enthalpy} if solid_enthalpy else {})}
