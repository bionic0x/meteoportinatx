"""H10-RC2 conditional native interval energy replay; no hourly disaggregation."""
import hashlib
import json
import re
from dataclasses import asdict
from datetime import timedelta

from alp_validation import stamp
from alp_surface_energy import Pack, finite, step_native_interval

MODELS = {"GFS025": 3600, "IFS025": 10800}
FLUXES = {"sw", "lw", "surface_c", "albedo", "sensible", "latent", "ground", "rain_heat"}
HYPOTHESES = {"surface_c", "albedo", "sensible", "latent", "ground"}


def replay(spec):
    if spec.get("schema") != "alp-h10-native-interval-input/1" or spec.get("basis") != "conditional_scenario":
        raise ValueError("explicit scenario contract required")
    model = spec.get("model")
    if model not in MODELS:
        raise ValueError("unsupported native model")
    dt = MODELS[model]
    cycle = stamp(spec["cycle_utc"])
    point = spec["native_cell"]
    if not isinstance(point, list) or len(point) != 2 or not all(finite(x) for x in point):
        raise ValueError("missing native cell")
    if not -90 <= point[0] <= 90 or not -180 <= point[1] <= 360:
        raise ValueError("invalid native cell")
    state = Pack(**spec["initial_pack"])
    if spec.get("initial_basis") != "hypothesis":
        raise ValueError("native grid state is not a piste observation")
    rows = spec["intervals"]
    if not 1 <= len(rows) <= 240 or len(rows)*dt > 240*3600:
        raise ValueError("invalid interval horizon")
    boundary = stamp(spec["initial_valid_at"])
    if boundary < cycle:
        raise ValueError("initial state before cycle")
    initial_mass = state.ice+state.liquid
    results = []
    total = dict(net_j_m2=0., runoff_kg_m2=0., vapor_kg_m2=0.,
                 melt_kg_m2=0., refreeze_kg_m2=0., unallocated_j_m2=0.)
    for row in rows:
        start, end = stamp(row["start_utc"]), stamp(row["end_utc"])
        if start != boundary or end-start != timedelta(seconds=dt):
            raise ValueError("gap, overlap or nonnative interval")
        if (row["model"] != model or stamp(row["cycle_utc"]) != cycle
                or row["native_cell"] != point):
            raise ValueError("mixed model, cycle or cell")
        if row.get("radiation_basis") != "native_interval_mean":
            raise ValueError("radiation must retain native interval support")
        hashes = row.get("source_sha256")
        if not isinstance(hashes, dict) or set(hashes) != {"sw","lw"}:
            raise ValueError("missing radiation provenance")
        for digests in hashes.values():
            if not isinstance(digests,list) or not digests or any(
                    not isinstance(d,str) or not re.fullmatch(r"[a-f0-9]{64}",d) for d in digests):
                raise ValueError("invalid source digest")
        flux = row["flux"]
        if set(flux) != FLUXES or not all(finite(x) for x in flux.values()):
            raise ValueError("missing scalar forcing; interval-only cannot enter state replay")
        if row.get("hypothesis_fields") != sorted(HYPOTHESES):
            raise ValueError("explicit surface and turbulent hypotheses required")
        if flux["rain_heat"] != 0:
            raise ValueError("rain mass and enthalpy unsupported")
        # No natural/technical deposition, no control or hydraulic extrapolation.
        if set(row.get("excluded_processes",[])) != {"precipitation","snowmaking","compaction"}:
            raise ValueError("declare excluded processes")
        vapor = row["vapor_kg_m2"]
        state, ledger = step_native_interval(state, **flux, vapor_kg=vapor, dt=dt)
        for k in total:
            total[k] += ledger[k]
        boundary = end
        results.append({"start_utc":start.isoformat(),"end_utc":end.isoformat(),
                        "duration_seconds":dt,"pack":asdict(state),"energy":ledger,
                        "source_sha256":hashes,"basis":"conditional_scenario"})
    residual = initial_mass+total["vapor_kg_m2"]-total["runoff_kg_m2"]-state.ice-state.liquid
    if abs(residual)>1e-7:
        raise ArithmeticError("integrated mass balance failed")
    return {"schema":"alp-h10-native-interval-replay/1","model":model,
            "cycle_utc":cycle.isoformat(),"native_cell":point,
            "basis":"conditional_scenario","calibrated":False,"operational":False,
            "native_duration_seconds":dt,"intervals":results,"totals":total,
            "mass_residual_kg_m2":residual,"actual_production":None,"actual_opening":None,
            "excluded_processes":["precipitation","snowmaking","compaction"]}


def build(raw):
    return {**replay(json.loads(raw)),"input_sha256":hashlib.sha256(raw).hexdigest()}
