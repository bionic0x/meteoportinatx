"""RC1.3 conditional neutral bulk flux adapter, no live acquisition."""
import math
from alp_surface_energy import LS, finite

CP=1004.0
RD=287.05
EPS=0.622


def saturation_pa(t):
    # Approximation over ice below freezing, liquid above.
    a,b=(22.46,272.62) if t<0 else (17.62,243.12)
    return 611.2*math.exp(a*t/(b+t))


def humidity(e,p):
    if not 0<=e<p:
        raise ValueError("invalid vapor pressure")
    return EPS*e/(p-(1-EPS)*e)


def adapt(row, *, surface_c, albedo, transfer_coefficient, ground_w_m2):
    """One hour, horizontal radiation, neutral exchange coefficient hypothesis.
    Required meteorology in explicit SI units; rain unsupported by RC1 replay.
    """
    keys=("air_c","dewpoint_c","pressure_pa","wind_ms","shortwave_w_m2",
          "longwave_w_m2","solid_kg_m2","rain_kg_m2")
    if not all(finite(row.get(k)) for k in keys):
        raise ValueError("missing atmospheric field")
    t,td,p,u,sw,lw,snow,rain=(row[k] for k in keys)
    if not all(finite(x) for x in (surface_c,albedo,transfer_coefficient,ground_w_m2)):
        raise ValueError("missing surface hypothesis")
    if not (-80<=td<=t<=50 and 30000<=p<=110000 and 0<=u<=100
            and 0<=sw<=1600 and 0<=lw<=800 and snow>=0 and rain==0
            and -80<=surface_c<=0 and 0<=albedo<=1 and 0<transfer_coefficient<=.02):
        raise ValueError("unsupported atmospheric or surface state")
    qa=humidity(saturation_pa(td),p)
    qs=humidity(saturation_pa(surface_c),p)
    rho=p/(RD*(t+273.15)*(1+.61*qa))
    exchange=rho*transfer_coefficient*u
    sensible=CP*exchange*(t-surface_c)
    vapor_rate=exchange*(qa-qs)
    return {"natural_solid_kg_m2":snow,"energy":{
        "sw":sw,"lw":lw,"surface_c":surface_c,"albedo":albedo,
        "sensible":sensible,"latent":LS*vapor_rate,"ground":ground_w_m2,
        "rain_heat":0,"vapor_kg":vapor_rate*3600},
        "basis":"neutral_bulk_hypothesis","calibrated":False}
