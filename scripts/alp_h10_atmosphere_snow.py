"""RC3 conditional bulk atmosphere/dry-snow coupling, no live acquisition."""
from alp_surface_energy import CI, LS, finite, step_solid_vapor
from geo05_grandvalira_turbulent_interval import turbulent


def advance(pack, *, air_c, dewpoint_c, pressure_hpa, wind_ms, transfer_coefficient,
            sw, lw, albedo, ground, dt):
    """Reuse the GEO-05 ice-saturation neutral flux hypothesis.

    Inputs are explicit scenario forcing, not instantaneous samples converted
    into interval means. Surface equals bulk ice temperature. The existing
    dry-solid enthalpy path rejects unsupported wet-snow vapor exchange.
    """
    if not all(finite(v) for v in (pack.ice,pack.cold,dt)) or pack.ice<=0 or not 0<dt<=3600:
        raise ValueError("invalid state or numerical step")
    surface_c=-pack.cold/(pack.ice*CI)
    h,le,mdot=turbulent(air_c,dewpoint_c,pressure_hpa,wind_ms,surface_c,transfer_coefficient)
    vapor=mdot*dt
    if abs(le-LS*mdot)>1e-8:
        raise ValueError("latent phase mismatch")
    end,ledger=step_solid_vapor(pack,sw=sw,lw=lw,albedo=albedo,sensible=h,latent=le,
                                ground=ground,vapor_kg=vapor,dt=dt)
    return end,{**ledger,"surface_c":surface_c,"basis":"conditional_neutral_ice_exchange",
                "calibrated":False,"operational":False}
