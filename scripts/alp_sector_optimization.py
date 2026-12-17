"""H10.5 exact bounded enumeration of discrete scenario schedules."""
from dataclasses import dataclass, asdict
from itertools import product
import math


@dataclass(frozen=True)
class Sector:
    id: str
    area_m2: float
    initial_kg: float
    target_kg: float
    predecessors: tuple  # all required, directed scenario dependencies


@dataclass(frozen=True)
class Action:
    water_m3: float
    energy_kwh: float
    retained_kg: float


def valid(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def optimize(sectors, options, losses, refill, water_initial, water_capacity,
             reserve, hourly_water_cap, hourly_energy_cap, price,
             max_nodes=200000):
    """Exact over supplied discrete options, NOT continuous network optimum.
    options[hour][sector] = feasible machine-level options incl. off.
    losses[scenario][hour][sector] = exogenous mass loss kg, after deposition.
    Shared water/power caps apply hourly. Circuit feasibility must be encoded
    in options upstream; shared circuit constraints are not represented.
    Maximize worst-case connected terminal area, then mean connected area,
    then minimize electricity cost and water. Equal scenario weights.
    """
    sectors = tuple(sectors)
    ids = [s.id for s in sectors]
    if not ids or len(set(ids)) != len(ids) or any(not isinstance(i,str) or not i for i in ids):
        raise ValueError("invalid sectors")
    for s in sectors:
        if not all(valid(x) for x in (s.area_m2,s.initial_kg,s.target_kg)) or min(s.area_m2,s.target_kg)<=0:
            raise ValueError("invalid sector mass/area")
        if not set(s.predecessors)<=set(ids) or s.id in s.predecessors:
            raise ValueError("invalid dependency")
    # Require DAG; cycle never silently implies inaccessible pistes.
    ready=set()
    while len(ready)<len(ids):
        new={s.id for s in sectors if set(s.predecessors)<=ready}
        if new<=ready:
            raise ValueError("cyclic dependencies")
        ready|=new
    h=len(options)
    if not 1<=h<=72 or not losses or any(len(x)!=h for x in (refill,hourly_water_cap,hourly_energy_cap,price)):
        raise ValueError("invalid horizon")
    if not all(valid(x) for x in (water_initial,water_capacity,reserve,*refill,*hourly_water_cap,*hourly_energy_cap,*price)) or not reserve<=water_initial<=water_capacity:
        raise ValueError("invalid resource input")
    if type(max_nodes) is not int or not 1<=max_nodes<=2000000:
        raise ValueError("invalid search limit")
    for t in range(h):
        if set(options[t])!=set(ids):
            raise ValueError("missing action choices")
        for choices in options[t].values():
            if not choices or Action(0,0,0) not in choices:
                raise ValueError("off option required")
            for a in choices:
                if not all(valid(x) for x in (a.water_m3,a.energy_kwh,a.retained_kg)) or a.retained_kg>1000*a.water_m3 or (a.water_m3==0 and a.energy_kwh!=0):
                    raise ValueError("invalid action")
    for scenario in losses:
        if len(scenario)!=h or any(set(row)!=set(ids) or not all(valid(x) for x in row.values()) for row in scenario):
            raise ValueError("invalid scenario losses")
    nodes=0
    candidates=0
    best=None
    truncated=False
    def connected(masses):
        open_ids=set()
        while True:
            new={s.id for s,m in zip(sectors,masses) if m>=s.target_kg-1e-8 and set(s.predecessors)<=open_ids}
            if new<=open_ids:
                return sum(s.area_m2 for s in sectors if s.id in open_ids)
            open_ids|=new
    def visit(t,water,masses,cost,used,history):
        nonlocal nodes,candidates,best,truncated
        if nodes>=max_nodes:
            truncated=True
            return
        nodes+=1
        if t==h:
            areas=[connected(m) for m in masses]
            score=(min(areas),sum(areas)/len(areas),-cost,-used)
            if best is None or score>best[0]:
                best=(score,history,water,areas)
            return
        available=min(water_capacity,water+refill[t])
        for actions in product(*(options[t][i] for i in ids)):
            if candidates>=max_nodes:
                truncated=True
                return
            candidates+=1
            w=sum(a.water_m3 for a in actions)
            e=sum(a.energy_kwh for a in actions)
            if w>min(available-reserve,hourly_water_cap[t])+1e-8 or e>hourly_energy_cap[t]+1e-8:
                continue
            next_mass=[[max(0,m+a.retained_kg-losses[k][t][i]) for i,m,a in zip(ids,state,actions)] for k,state in enumerate(masses)]
            visit(t+1,available-w,next_mass,cost+e*price[t],used+w,
                  history+[{"hour":t,"water_m3":w,"energy_kwh":e,"storage_end_m3":available-w,"spill_m3":max(0,water+refill[t]-water_capacity),"actions":{i:asdict(a) for i,a in zip(ids,actions)}}])
    visit(0,water_initial,[[s.initial_kg for s in sectors] for _ in losses],0,0,[])
    return {"status":"SEARCH_LIMIT" if truncated else "EXACT_DISCRETE_OPTIMUM",
            "nodes":nodes,"candidates":candidates,"solution":None if best is None else {
                "worst_connected_m2":best[0][0],"mean_connected_m2":best[0][1],
                "cost_eur":-best[0][2],"water_m3":-best[0][3],"schedule":best[1],
                "storage_end_m3":best[2],"scenario_areas_m2":best[3]},
            "calibrated":False,"actual_opening":None,"scope":"conditional discrete scenario; not operational graph"}
