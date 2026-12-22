"""Research-only dry H10 prognostic coupling to zero-storage skin."""
from alp_surface_energy import Pack, CI, LS, SIGMA, finite
from geo05_grandvalira_turbulent_interval import turbulent
from geo_obs_h10_skin_shadow import skin


def advance(pack, met, sw, lw, conductance, dt, *, albedo=.8, ground=0.):
    """Atomic solid-vapor step. Never cross into unresolved wet phase.

    The skin's net flux enters the bulk once, and signed vapor sensible
    enthalpy crosses the surface at skin temperature. No precipitation,
    wet evaporation, compaction, drainage, or prognostic albedo.
    """
    if (not all(finite(v) for v in (pack.ice, pack.liquid, pack.cold, dt, ground))
            or pack.ice <= 0 or pack.liquid != 0 or not 0 <= pack.cold <= 50*CI*pack.ice
            or not 0 < dt <= 300):
        raise ValueError("outside dry prognostic domain")
    bulk = -pack.cold/(CI*pack.ice)
    result = skin(bulk, met, sw, lw, conductance, albedo=albedo)
    if result["status"] != "DRY_SKIN_ROOT":
        return {"status": result["status"], "committed": False, "pack": pack,
                "skin": result, "operational": False}
    ts = result["skin_c"]
    sensible, latent, rate = turbulent(met["air_c"], met["dewpoint_c"],
                                       met["pressure_hpa"], met["wind_ms"], ts, .002)
    dm = rate*dt
    rad = (1-albedo)*sw+.99*(lw-SIGMA*(ts+273.15)**4)
    q = rad+sensible+latent
    if abs(q-conductance*(ts-bulk)) > 1e-7 or abs(latent*dt-LS*dm) > 1e-7:
        raise ArithmeticError("surface or latent identity")
    adv = CI*ts*dm
    external = (q+ground)*dt+adv
    mass = pack.ice+dm
    cold = pack.cold-external
    if mass <= 0 or not 0 <= cold <= 50*CI*mass:
        return {"status": "DRY_STATE_BOUNDARY", "committed": False, "pack": pack,
                "skin": result, "operational": False}
    end = Pack(mass, 0., cold)
    mr = end.ice-pack.ice-dm
    er = pack.cold-end.cold-external
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("dry step closure")
    return {"status": "COMPLETE_DRY", "committed": True, "pack": end, "skin": result,
            "vapor_kg_m2": dm, "radiation_j_m2": rad*dt, "sensible_j_m2": sensible*dt,
            "latent_j_m2": latent*dt, "ground_j_m2": ground*dt,
            "vapor_advected_j_m2": adv, "net_external_j_m2": external,
            "mass_residual_kg_m2": mr, "energy_residual_j_m2": er,
            "operational": False}
