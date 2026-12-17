"""H10.4 scenario controller: target retained snow, subject to H10.3 constraints."""
from dataclasses import dataclass, replace
from alp_resource_constraints import Request, bounded, dispatch


@dataclass(frozen=True)
class Sector:
    id: str
    area_m2: float
    depth_cm: float
    target_cm: float
    added_density_kg_m3: float
    forecast_loss_cm: float  # exogenous net loss over selected lookahead
    restart_margin_cm: float
    was_running: bool
    machine: Request  # one aggregate controllable unit, non-overlapping footprint


def control(reservoir, circuits, sectors, max_site_kw, dt_h=1., price_eur_kwh=None):
    """One interval; no autonomous machinery control or forecast skill claim."""
    if not bounded(dt_h, 1e-6, 1):
        raise ValueError("invalid interval")
    if price_eur_kwh is not None and not bounded(price_eur_kwh):
        raise ValueError("invalid price")
    sectors = list(sectors)
    requests, decisions, by_id = [], {}, {}
    for s in sectors:
        q = s.machine
        if not isinstance(s.id, str) or not s.id or s.id in by_id or q.id != s.id:
            raise ValueError("invalid or duplicate sector identity")
        by_id[s.id] = s
        if not (bounded(s.area_m2, 1e-6) and bounded(s.depth_cm)
                and bounded(s.target_cm) and bounded(s.added_density_kg_m3, 1, 917)
                and bounded(s.forecast_loss_cm) and bounded(s.restart_margin_cm)
                and type(s.was_running) is bool
                and bounded(q.retention, 0, 1) and bounded(q.max_flow_m3h)
                and bounded(q.min_flow_m3h, 0, q.max_flow_m3h)):
            raise ValueError("unknown or invalid control parameter")
        projected = max(0., s.depth_cm-s.forecast_loss_cm)
        # Gross target includes forecast losses, without credit for unmodelled snowfall.
        deficit = max(0., s.target_cm+s.forecast_loss_cm-s.depth_cm)
        need_kg = deficit/100*s.area_m2*s.added_density_kg_m3
        wanted = need_kg/(1000*q.retention*dt_h) if q.retention > 0 else 0.
        eligible = deficit > 0 and (s.was_running or deficit > s.restart_margin_cm)
        rate = min(wanted, q.max_flow_m3h) if eligible else 0.
        if deficit == 0:
            reason = "TARGET_REACHED"
        elif not eligible:
            reason = "HYSTERESIS"
        elif q.retention == 0:
            reason = "NO_RETENTION"
        elif q.max_flow_m3h == 0:
            reason = "WEATHER_OR_AVAILABILITY"
        elif rate < q.min_flow_m3h:
            reason = "BELOW_MINIMUM_FLOW"
            rate = 0.
        else:
            reason = "REQUESTED"
        requests.append(replace(q, max_flow_m3h=rate,
                                min_flow_m3h=q.min_flow_m3h if rate > 0 else 0.))
        decisions[s.id] = {"projected_depth_without_production_cm": projected,
                           "deficit_cm": deficit, "requested_m3h": rate, "reason": reason}
    result = dispatch(reservoir, circuits, requests, max_site_kw, dt_h)
    for row in result["allocations"]:
        s, d = by_id[row["id"]], decisions[row["id"]]
        added = row["retained_kg"]/s.added_density_kg_m3/s.area_m2*100
        end = s.depth_cm+added
        projected = max(0., end-s.forecast_loss_cm)
        d.update({"added_cm": added, "depth_after_deposition_cm": end,
                  "projected_depth_cm": projected, "remaining_deficit_cm": max(0., s.target_cm-projected),
                  "running": row["flow_m3h"] > 0,
                  "energy_cost_eur": None if price_eur_kwh is None else row["energy_kwh"]*price_eur_kwh,
                  "energy_eur_per_added_cm": None if price_eur_kwh is None or added == 0 else
                      row["energy_kwh"]*price_eur_kwh/added})
        if d["reason"] == "REQUESTED" and row["flow_m3h"] < d["requested_m3h"]-1e-8:
            d["reason"] = "RESOURCE_LIMIT"
        if added > d["deficit_cm"]+1e-8:
            raise ArithmeticError("target overshoot")
    return {**result, "decisions": decisions, "scope": "conditional scenario; no actual operation"}
