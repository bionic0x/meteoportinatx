"""H10-RC1 first coupled hourly replay, explicit synthetic/scenario inputs."""
from dataclasses import dataclass, replace, asdict
from datetime import timedelta
import hashlib
import json

from alp_validation import stamp
from alp_surface_energy import Pack, step, check_cold_domain
from alp_resource_constraints import Reservoir, Circuit, Request, bounded
from alp_snowmaking_control import Sector, control


@dataclass(frozen=True)
class Patch:
    id: str
    area_m2: float
    density_kg_m3: float  # constant bulk solid density, no compaction
    target_cm: float
    restart_margin_cm: float
    pack: Pack
    running: bool


def replay(patches, reservoir, circuits, hours):
    """Couple controller, dispatch, deposition and energy ledger.

    All inputs are scenarios. Depth = solid mass / prescribed density.
    Deposited natural and technical snow enter at zero cold deficit.
    No rain mass, no prognostic surface fluxes, no bare-soil energy model.
    The controller receives explicit forward loss, not an inferred forecast.
    """
    patches=list(patches)
    circuits=list(circuits)
    hours=list(hours)
    if not patches or not 1<=len(hours)<=240:
        raise ValueError("invalid replay size")
    state={}
    for p in patches:
        if not isinstance(p.id,str) or not p.id or p.id in state:
            raise ValueError("duplicate or invalid patch")
        if not (bounded(p.area_m2,1e-6) and bounded(p.density_kg_m3,1,917)
                and bounded(p.target_cm) and bounded(p.restart_margin_cm)
                and type(p.running) is bool
                and all(bounded(x) for x in (p.pack.ice,p.pack.liquid,p.pack.cold))
                and not (p.pack.cold>0 and p.pack.liquid>0)
                and not (p.pack.ice==0 and (p.pack.liquid>0 or p.pack.cold>0))):
            raise ValueError("invalid patch")
        check_cold_domain(p.pack.ice,p.pack.cold)
        state[p.id]=p
    times=[stamp(h["valid_at"]) for h in hours]
    if any(b-a!=timedelta(hours=1) for a,b in zip(times,times[1:])):
        raise ValueError("noncontiguous hourly axis")
    initial_mass=sum((p.pack.ice+p.pack.liquid)*p.area_m2 for p in patches)
    initial_storage=reservoir.storage_m3
    total=dict(water_m3=0.,refill_m3=0.,spill_m3=0.,energy_kwh=0.,
               natural_kg=0.,technical_kg=0.,production_loss_kg=0.,vapor_kg=0.,runoff_kg=0.)
    results=[]
    for h,t in zip(hours,times):
        forcing=h["patches"]
        if set(forcing)!=set(state):
            raise ValueError("missing or extra patch forcing")
        if not bounded(h["refill_m3h"]):
            raise ValueError("invalid refill")
        reservoir=replace(reservoir,refill_m3h=h["refill_m3h"])
        sectors=[]
        deposited={}
        for i,p in state.items():
            f=forcing[i]
            natural=f["natural_solid_kg_m2"]
            if not bounded(natural):
                raise ValueError("missing natural solid mass")
            pack=replace(p.pack,ice=p.pack.ice+natural)
            deposited[i]=pack
            machine=Request(**f["machine"])
            sectors.append(Sector(i,p.area_m2,pack.ice/p.density_kg_m3*100,
                                  p.target_cm,p.density_kg_m3,f["forecast_loss_cm"],
                                  p.restart_margin_cm,p.running,machine))
            total["natural_kg"]+=natural*p.area_m2
        d=control(reservoir,circuits,sectors,h["max_site_kw"],price_eur_kwh=h.get("price_eur_kwh"))
        reservoir=replace(reservoir,storage_m3=d["storage_end_m3"])
        for src,dst in (("withdrawal_m3","water_m3"),("refill_m3","refill_m3"),
                        ("spill_m3","spill_m3"),("energy_kwh","energy_kwh")):
            total[dst]+=d[src]
        outputs={}
        for a in d["allocations"]:
            i=a["id"]
            p=state[i]
            f=forcing[i]
            pack=deposited[i]
            pack=replace(pack,ice=pack.ice+a["retained_kg"]/p.area_m2)
            total["technical_kg"]+=a["retained_kg"]
            total["production_loss_kg"]+=a["loss_kg"]
            if pack.ice==0:
                # A bare patch is outside this energy model; never imply known fluxes.
                raise ValueError("bare patch without deposition requires separate surface model")
            flux=f["energy"]
            if set(flux)!={"sw","lw","surface_c","albedo","sensible","latent","ground","rain_heat","vapor_kg"}:
                raise ValueError("incomplete or unexpected energy forcing")
            if flux["rain_heat"]!=0:
                raise ValueError("rain mass/enthalpy not supported")
            end,ledger=step(pack,**flux)
            total["vapor_kg"]+=ledger["vapor_kg_m2"]*p.area_m2
            total["runoff_kg"]+=ledger["runoff_kg_m2"]*p.area_m2
            state[i]=replace(p,pack=end,running=d["decisions"][i]["running"])
            outputs[i]={"pack":asdict(end),"depth_cm":end.ice/p.density_kg_m3*100,
                        "decision":d["decisions"][i],"energy_ledger":ledger}
        results.append({"valid_at":t.isoformat(),"storage_m3":reservoir.storage_m3,
                        "dispatch":d,"patches":outputs})
    final_mass=sum((p.pack.ice+p.pack.liquid)*p.area_m2 for p in state.values())
    mass_residual=initial_mass+total["natural_kg"]+total["technical_kg"]+total["vapor_kg"]-total["runoff_kg"]-final_mass
    water_residual=initial_storage+total["refill_m3"]-total["spill_m3"]-total["water_m3"]-reservoir.storage_m3
    production_residual=1000*total["water_m3"]-total["technical_kg"]-total["production_loss_kg"]
    if any(abs(v)>1e-6*max(1.,initial_mass,1000*total["water_m3"]) for v in (mass_residual,1000*water_residual,production_residual)):
        raise ArithmeticError("integrated ledger closure failed")
    return {"schema":"alp-h10-replay/1","basis":"scenario","calibrated":False,
            "actual_production":None,"actual_opening":None,"hours":results,"totals":total,
            "mass_residual_kg":mass_residual,"water_residual_m3":water_residual,
            "production_residual_kg":production_residual}


def build(raw):
    s=json.loads(raw)
    if s.get("schema")!="alp-h10-replay-input/1" or s.get("basis")!="scenario":
        raise ValueError("explicit scenario contract required")
    patches=[Patch(**{**p,"pack":Pack(**p["pack"])}) for p in s["patches"]]
    result=replay(patches,Reservoir(**s["reservoir"]),[Circuit(**c) for c in s["circuits"]],s["hours"])
    return {**result,"input_sha256":hashlib.sha256(raw).hexdigest()}
