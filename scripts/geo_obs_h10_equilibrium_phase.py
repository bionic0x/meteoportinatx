"""Research equilibrium H10 phase transition; no surface-water routing."""
from alp_surface_energy import Pack, CI, LF, LS, SIGMA, finite
from geo05_grandvalira_turbulent_interval import turbulent
from geo_obs_h10_skin_shadow import skin


def enthalpy(p):
    return LF*p.liquid-p.cold


def advance(p, met, sw, lw, g, dt, *, albedo=.8, ground=0.):
    """Instant bulk ice/water equilibrium, with zero-storage skin.

    A 0 C skin does not imply a wet bulk. Any surface melt is assumed
    immediately equilibrated with bulk cold content. This is a declared
    hypothesis, not a resolved wetting front or hydraulic calculation.
    """
    if (not all(finite(v) for v in (p.ice,p.liquid,p.cold,dt,ground))
            or p.ice<=0 or p.liquid<0 or not 0<=p.cold<=50*CI*p.ice
            or (p.liquid>0 and p.cold>0) or not 0<dt<=300):
        raise ValueError("outside equilibrium state domain")
    bulk=-p.cold/(CI*p.ice)
    sk=skin(bulk,met,sw,lw,g,albedo=albedo)
    def reject(status):
        return {"status":status,"committed":False,"pack":p,"operational":False}
    if sk["skin_c"] is None:
        return reject(sk["status"])
    ts=sk["skin_c"]
    sensible,latent_ice,rate=turbulent(met["air_c"],met["dewpoint_c"],
                                       met["pressure_hpa"],met["wind_ms"],ts,.002)
    dm=rate*dt
    # At zero the vapor pressure of ice/water coincides. If initial
    # liquid exists at the phase limit, select liquid exchange explicitly.
    wet=ts==0. and p.liquid>0
    available=p.liquid if wet else p.ice
    if dm<0 and -dm>available:
        return reject("VAPOR_RESERVOIR_EXHAUSTED")
    latent=latent_ice-LF*rate if wet else latent_ice
    adv=(LF if wet else CI*ts)*dm
    if abs(latent*dt+adv-(LS+(0. if wet else CI*ts))*dm)>1e-7:
        raise ArithmeticError("vapor enthalpy identity")
    rad=(1-albedo)*sw+.99*(lw-SIGMA*(ts+273.15)**4)
    q=rad+sensible+latent
    energy=(q+ground)*dt+adv
    mass=p.ice+p.liquid+dm
    h=enthalpy(p)+energy
    if mass<=0 or h>=LF*mass or h< -50*CI*mass:
        return reject("EQUILIBRIUM_DOMAIN_EXIT")
    liquid=max(0.,h/LF)
    end=Pack(mass-liquid,liquid,max(0.,-h))
    mr=end.ice+end.liquid-p.ice-p.liquid-dm
    er=enthalpy(end)-enthalpy(p)-energy
    if abs(mr)>1e-8 or abs(er)>1e-5:
        raise ArithmeticError("equilibrium closure")
    return {"status":"COMPLETE_EQUILIBRIUM","committed":True,"pack":end,
            "skin_c":ts,"skin_status":sk["status"],"vapor_phase":"LIQUID" if wet else "ICE",
            "vapor_kg_m2":dm,"radiation_j_m2":rad*dt,"sensible_j_m2":sensible*dt,
            "latent_j_m2":latent*dt,"vapor_advected_j_m2":adv,"ground_j_m2":ground*dt,
            "net_external_j_m2":energy,"net_liquid_change_kg_m2":end.liquid-p.liquid,
            "mass_residual_kg_m2":mr,"energy_residual_j_m2":er,
            "operational":False,"drainage_modelled":False}
