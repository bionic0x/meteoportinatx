"""H10.3: deterministic feasible snowmaking dispatch, not an optimal schedule."""
from dataclasses import dataclass
import math


def bounded(x, lo=0., hi=math.inf):
    return type(x) in (int, float) and math.isfinite(x) and lo <= x <= hi


@dataclass(frozen=True)
class Reservoir:
    storage_m3: float
    capacity_m3: float
    reserve_m3: float
    refill_m3h: float
    max_withdrawal_m3h: float


@dataclass(frozen=True)
class Circuit:
    id: str
    max_flow_m3h: float
    head_m: float  # total dynamic head, including required nozzle pressure
    pump_efficiency: float
    max_pump_kw: float


@dataclass(frozen=True)
class Request:
    id: str
    circuit: str
    max_flow_m3h: float  # weather-limited request, not installed capacity
    min_flow_m3h: float
    machine_kw: float  # fixed electrical draw while active
    retention: float
    priority: int


def pump_kwh_m3(head_m, efficiency):
    if not bounded(head_m) or not bounded(efficiency, 1e-6, 1):
        raise ValueError("invalid pump parameters")
    return 1000*9.80665*head_m/(3.6e6*efficiency)


def dispatch(reservoir, circuits, requests, max_site_kw, dt_h=1., basis="scenario"):
    """Greedy feasible dispatch in priority order (lower number first).
    
    Refill enters before withdrawal; overflow is explicit. No network pressure
    solution or shared upstream pumps. All inputs required, no implicit defaults.
    """
    r = reservoir
    if basis != "scenario":
        raise ValueError("only explicit scenarios supported; no operational claim")
    if not all(bounded(x) for x in (r.storage_m3, r.capacity_m3, r.reserve_m3,
                                    r.refill_m3h, r.max_withdrawal_m3h, max_site_kw)):
        raise ValueError("unknown or invalid capacity")
    if not bounded(dt_h, 1e-6, 1) or not r.reserve_m3 <= r.storage_m3 <= r.capacity_m3:
        raise ValueError("invalid reservoir state or interval")
    by_id = {}
    for c in circuits:
        if not isinstance(c.id, str) or not c.id or c.id in by_id:
            raise ValueError("invalid or duplicate circuit")
        if not bounded(c.max_flow_m3h) or not bounded(c.max_pump_kw):
            raise ValueError("unknown circuit capacity")
        by_id[c.id] = (c, pump_kwh_m3(c.head_m, c.pump_efficiency))
    seen = set()
    for q in requests:
        if not isinstance(q.id, str) or not q.id or q.id in seen or q.circuit not in by_id:
            raise ValueError("invalid request identity")
        seen.add(q.id)
        if not (bounded(q.max_flow_m3h) and bounded(q.min_flow_m3h, 0, q.max_flow_m3h)
                and bounded(q.machine_kw) and bounded(q.retention, 0, 1)
                and type(q.priority) is int):
            raise ValueError("unknown or invalid request")
    refill = r.refill_m3h*dt_h
    spill = max(0., r.storage_m3+refill-r.capacity_m3)
    available = r.storage_m3+refill-spill
    flow_left = min(r.max_withdrawal_m3h, (available-r.reserve_m3)/dt_h)
    site_left = max_site_kw
    used = {c: 0. for c in by_id}
    pumping = {c: 0. for c in by_id}
    rows = []
    for q in sorted(requests, key=lambda a: (a.priority, a.id)):
        c, specific = by_id[q.circuit]
        limits = {"request": q.max_flow_m3h, "reservoir": flow_left,
                  "circuit_flow": c.max_flow_m3h-used[c.id]}
        if specific > 0:
            limits["circuit_pump"] = (c.max_pump_kw-pumping[c.id])/specific
            limits["site_power"] = (site_left-q.machine_kw)/specific
        rate = max(0., min(limits.values())) if site_left >= q.machine_kw else 0.
        if rate < q.min_flow_m3h:
            rate = 0.
        machine = q.machine_kw if rate > 0 else 0.
        pump = rate*specific
        used[c.id] += rate
        pumping[c.id] += pump
        flow_left = max(0., flow_left-rate)
        site_left = max(0., site_left-machine-pump)
        water = rate*dt_h
        snow = water*1000*q.retention
        rows.append({"id": q.id, "circuit": c.id, "flow_m3h": rate, "water_m3": water,
                     "retained_kg": snow, "loss_kg": water*1000-snow,
                     "machine_kw": machine, "pump_kw": pump,
                     "energy_kwh": (machine+pump)*dt_h})
    withdrawal = sum(row["water_m3"] for row in rows)
    storage = available-withdrawal
    energy = sum(row["energy_kwh"] for row in rows)
    residual = r.storage_m3+refill-spill-withdrawal-storage
    if (storage < r.reserve_m3-1e-8 or energy > max_site_kw*dt_h+1e-8
            or withdrawal > r.max_withdrawal_m3h*dt_h+1e-8 or abs(residual)>1e-8
            or any(used[k]>c.max_flow_m3h+1e-8 or pumping[k]>c.max_pump_kw+1e-8
                   for k,(c,_) in by_id.items())):
        raise ArithmeticError("resource constraint violated")
    return {"basis": basis, "calibrated": False, "actual_production": None,
            "storage_end_m3": storage, "refill_m3": refill, "spill_m3": spill,
            "withdrawal_m3": withdrawal, "energy_kwh": energy,
            "water_residual_m3": residual, "allocations": rows}
