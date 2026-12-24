"""H11 24 h runoff at WFJ: published snow permeability instead of a fixed 1e-4 m/s.

The gravity law, cubic exponent and 5 % mass retention of geo_obs_h11_hydraulic_skin are kept. Only
the saturated conductivity changes: Calonne et al. (2012), The Cryosphere 6, 939-951, from each
cell's dry density and one assumed equivalent-sphere radius. Everything in PROTOCOL was fixed on the
30 windows already seen (nivo_h11_melt); 'select' then freezes other windows together with the code
fingerprints, and 'evaluate' refuses to run if either changed.
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import nivo_h11_melt as melt
from alp_h11_layer_enthalpy import WATER_DENSITY, diagnose
from alp_surface_energy import LF
from geo05_snow_density_volume import ICE_DENSITY
from geo_obs_h11_hydraulic_skin import hydraulic
from geo_obs_spatial_operator import sha
from geo_obs_wfj_holdout_protocol import exclusions, select as earlier_holdout
from geo_obs_wfj_positive import LOCAL, STEP, metric, observations, source, utc
from geo_obs_wfj_state_sensitivity import valid
from nivo_h11_remesh import replay

MANIFEST = Path(__file__).resolve().parents[1]/"docs/datos/geo-obs/nivo-runoff-windows-20261224.json"
PROTOCOL = {
    "equivalent_sphere_radius_mm": .5, "radius_sensitivity_mm": [.25, .75], "retention_mass_fraction": .05,
    "spin_up_days": 2, "rh_max": 1.07, "variant": "MELT", "ripe_days": 7, "ripe_mm": 1.,
    "initial_state": "RIPE if LYSI reached 1 mm in the 7 days before spin-up, else COLD",
    "required_runs": ["FIXED_1E-4", "CALONNE", "INSTANT"], "minimum_common_fraction": .9,
    "years": [y for y in range(1998, 2017) if y not in (2000, 2005)], "months": [5, 6],
    "buffer_days": 3, "seed": "NIVO-runoff-24h-v2", "minimum_warm_labels": 4,
    # (LYSI - rain) per positive degree-day over the 30 seen windows; 'seen' prints it.
    "degree_day_mm_c": 4.365,
    "target": "24 h sum of LYSI (mm w.e. per half hour); secondary, eight 3 h sums",
    "primary": "mean absolute error of CALONNE below FIXED_1E-4 on 24 h sums and below INSTANT on 3 h sums, both 95 % intervals by year below zero",
    "secondary": "24 h skill against PREVIOUS_24H and DEGREE_DAY, low power expected; no pass or fail",
    "power_on_seen_may_june": {"24h FIXED_1E-4": "about 1", "3h INSTANT": "about 1", "24h PREVIOUS_24H": "0.24 to 0.45"}}
VISCOSITY_0C = .001792


def conductivity(density, radius_mm):
    """Saturated hydraulic conductivity (m/s): permeability 3 r^2 exp(-0.013 rho) at 0 C."""
    return 3*(radius_mm*1e-3)**2*math.exp(-.013*density)*WATER_DENSITY*9.81/VISCOSITY_0C


def retained(ice, depth):
    """Water a cell keeps against gravity and its pore capacity (kg/m2), as in hydraulic()."""
    pore = max(0., depth-ice/ICE_DENSITY)*WATER_DENSITY
    share = PROTOCOL["retention_mass_fraction"]
    return min(pore, share*ice/(1-share)), pore


def moved(layers, change):
    """Water moves at 0 C carrying its latent enthalpy; depth is untouched."""
    return [{**x, "mass_kg_m2": x["mass_kg_m2"]+c, "enthalpy_j_m2": x["enthalpy_j_m2"]+LF*c} for x, c in zip(layers, change)]


def drainage(radius_mm):
    """Same donor scheme as hydraulic(): old-state fluxes, bottom-up, receiver limited by its air volume."""
    def route(layers, dt, *, cos_slope=1.):
        old, new, flow = [diagnose(x) for x in layers], [dict(x) for x in layers], [0.]*len(layers)
        for i in reversed(range(len(layers))):
            ice, depth = old[i]["ice_kg_m2"], layers[i]["depth_m"]
            residual, pore = retained(ice, depth)
            mobile = max(0., old[i]["liquid_kg_m2"]-residual)
            se = min(1., mobile/(pore-residual)) if pore > residual else 0.
            amount = min(mobile, WATER_DENSITY*conductivity(ice/depth, radius_mm)*se**3*cos_slope*dt)
            if i+1 < len(layers):
                amount = min(amount, diagnose(new[i+1])["air_volume_m3_m2"]*ICE_DENSITY)
                new[i+1:i+2] = moved(new[i+1:i+2], [amount])
            new[i:i+1] = moved(new[i:i+1], [-amount])
            flow[i] = amount
        return new, flow, flow[-1]
    return route


def instant(layers, dt, *, cos_slope=1.):
    """Reference without transit time: a thawed cell passes on all water above retention at once.

    A cold cell first refreezes what reaches it, so the cold content still has to be paid.
    """
    out, flow, water = [], [], 0.
    for x in layers:
        cell = moved([x], [water])[0]
        d = diagnose(cell)
        water = max(0., d["liquid_kg_m2"]-retained(d["ice_kg_m2"], x["depth_m"])[0])
        out += moved([cell], [-water])
        flow.append(water)
    return out, flow, water


SMALL, LARGE = PROTOCOL["radius_sensitivity_mm"]
PUBLISHED = drainage(PROTOCOL["equivalent_sphere_radius_mm"])
RUNS = {"FIXED_1E-4": (None, None), "FIXED_1E-2": (lambda x, dt, *, cos_slope=1.: hydraulic(x, dt, ksat=1e-2, cos_slope=cos_slope), None),
        "CALONNE": (PUBLISHED, None), "INSTANT": (instant, None),  # (routing, imposed state)
        "CALONNE_SMALL": (drainage(SMALL), None), "CALONNE_LARGE": (drainage(LARGE), None), "CALONNE_COLD": (PUBLISHED, "COLD")}


def admit(rows):
    """Bounded sensor fixes, the same for spin-up and window: saturated RH and small negative ISWR."""
    out = []
    for t, raw in rows:
        v = dict(raw)
        if v["RH"] is not None and 1 < v["RH"] <= PROTOCOL["rh_max"]:
            v["RH"] = 1.
        if v["ISWR"] is not None and -4 <= v["ISWR"] < 0:
            v["ISWR"] = 0.
        if not valid(v):
            raise ValueError("forcing")
        out.append((t, v))
    return out


def initial_state(rows, j):
    """From past runoff only: a pack that already drained is wet at 0 C; otherwise cold and dry."""
    past = [v["LYSI"] for _, v in rows[max(0, j-48*PROTOCOL["ripe_days"]):j+1] if v["LYSI"] is not None]
    return "RIPE" if math.fsum(past) >= PROTOCOL["ripe_mm"] else "COLD"


def window(rows, i):
    """Admitted sequence from the last depth measured at least two days before, its lead, and LYSI before and during."""
    first = i-48*PROTOCOL["spin_up_days"]
    if first < 49 or i+48 >= len(rows):
        raise ValueError("support")
    j = next((k for k in range(first, first-49, -1) if rows[k][1]["HS"] is not None), None)
    if j is None or any(b[0]-a[0] != STEP for a, b in zip(rows[j:i+48], rows[j+1:i+49])):
        raise ValueError("spin-up support")
    if any(v["HS"] is None or not .1 <= v["HS"] <= 5 for _, v in rows[i:i+49]+[rows[j]]):
        raise ValueError("depth")
    before, during = ([v["LYSI"] for _, v in rows[a:b]] for a, b in ((i-47, i+1), (i+1, i+49)))
    if any(x is None or x < 0 for x in before+during):
        raise ValueError("lysimeter support")
    return admit(rows[j:i+49]), i-j, before, during


def used_windows(raw, receipts):
    """Everything recovered from earlier work, plus the 3 h holdout and the 30 melt windows."""
    out = exclusions(receipts)
    for w in earlier_holdout(raw, out)["windows"]+json.loads(melt.WINDOWS.read_text(encoding="utf-8"))["windows"]:
        out.append((*(datetime.fromisoformat(w[k]).astimezone(LOCAL).replace(tzinfo=None) for k in ("start_utc", "end_utc")), "earlier window"))
    out.append((datetime(2017, 1, 3, 9, 30), datetime(2017, 1, 9, 9, 30), "144 h replay"))
    return out


def choose(rows, used):
    """Season, warmth and support only: the amount or presence of runoff never enters."""
    gap, day = timedelta(days=PROTOCOL["buffer_days"]), timedelta(days=1)
    pools, inventory, chosen = {}, [], []
    for i, (t, _) in enumerate(rows):
        start = t-timedelta(hours=1)  # source labels are UTC+1
        if t.year not in PROTOCOL["years"] or start.month not in PROTOCOL["months"] or (start.hour, start.minute) != (0, 0):
            continue
        if any(t <= b+gap and t+day >= a-gap for a, b, _ in used):
            continue
        try:
            window(rows, i)
        except ValueError:
            continue
        if sum(v["TA"] > 273.15 for _, v in rows[i+1:i+49]) >= PROTOCOL["minimum_warm_labels"]:
            pools.setdefault(t.year, []).append((sha((PROTOCOL["seed"]+"|"+utc(t)).encode()), t))
    for year in PROTOCOL["years"]:
        picked = []
        for rank, t in sorted(pools.get(year, [])):
            if all(abs(t-x) > gap+day for x in picked):
                picked.append(t)
                chosen.append({"year": year, "start_utc": utc(t), "end_utc": utc(t+day), "rank": rank})
        inventory.append({"year": year, "eligible": len(pools.get(year, [])), "chosen": len(picked)})
    return chosen, inventory


def job(args):
    key, seq, lead, rho, state, law = args
    routing, imposed = RUNS[law]
    key = {**key, "law": law}
    try:
        run = replay(seq, melt.column(seq[0][1]["HS"], rho, imposed or state, False), melt.PROTOCOL["albedo"],
                     PROTOCOL["variant"], melt.solid, routing=routing)
    except (ValueError, ArithmeticError) as exc:
        return {**key, "complete": False, "status": f"{type(exc).__name__}: {exc}"[:200]}
    out = {**key, "complete": run["complete"], "status": run["status"], "mass_residual": run["mass_residual"]}
    if run["complete"]:
        total = [x["runoff_mm"] for x in run["points"][lead-1:]]
        out["runoff_mm"] = total[-1]-total[0]
        out["runoff_3h_mm"] = [b-a for a, b in zip(total[::6], total[6::6])]
    return out


def thirds(values):
    return [math.fsum(values[k:k+6]) for k in range(0, 48, 6)]


def target(rows, i, seq, lead, before, during):
    after = [v for _, v in rows[i+1:i+49]]
    heat = math.fsum(max(0., v["TA"]-273.15) for v in after)/48
    rain = math.fsum(v["PSUM"]*(1-melt.solid(v)) for v in after)
    return {"observed_mm": math.fsum(during), "observed_3h_mm": thirds(during), "previous_mm": math.fsum(before),
            "previous_3h_mm": thirds(before), "degree_days": heat, "rain_mm": rain,
            "degree_day_mm": PROTOCOL["degree_day_mm_c"]*heat+rain, "initial_hs_m": seq[0][1]["HS"], "state": initial_state(rows, i-lead)}


def compare(runs, targets, planned):
    """Paired errors on windows completed by the required runs; UNKNOWN below the minimum support."""
    by = {}
    for r in runs:
        by.setdefault(r["start_utc"], {})[r["law"]] = r
    common = [k for k, v in by.items() if all(v[x]["complete"] for x in PROTOCOL["required_runs"])]

    def table(field, **references):
        out = {law: {k: by[k][law][field] for k in common if by[k][law]["complete"]} for law in RUNS}
        return {**out, **{name: {k: targets[k][f] for k in common} for name, f in references.items()}}
    daily = table("runoff_mm", PREVIOUS_24H="previous_mm", DEGREE_DAY="degree_day_mm")
    blocks = table("runoff_3h_mm", PREVIOUS_24H="previous_3h_mm")

    def error(k, x):
        return abs(x-targets[k]["observed_mm"])

    def error_3h(k, x):
        return math.fsum(abs(p-o) for p, o in zip(x, targets[k]["observed_3h_mm"]))/8

    def against(values, loss, other):
        groups = {}
        for k in common:
            if k in values[other]:
                groups.setdefault(targets[k]["year"], []).append(loss(k, values["CALONNE"][k])-loss(k, values[other][k]))
        return melt.gain(groups)
    seen = [targets[k]["observed_mm"] for k in common]
    primary = {"24h FIXED_1E-4": against(daily, error, "FIXED_1E-4"), "3h INSTANT": against(blocks, error_3h, "INSTANT")}
    limits = [x["ci95_by_year"] for x in primary.values()]
    enough = common and len(common) >= PROTOCOL["minimum_common_fraction"]*planned
    return {"planned": planned, "common": len(common), "completed": {law: sum(v[law]["complete"] for v in by.values()) for law in RUNS},
            "observed_mean_mm": math.fsum(seen)/len(seen) if seen else None, "observed_below_1mm": sum(x < 1 for x in seen),
            "daily": {n: {**metric([(x, targets[k]["observed_mm"]) for k, x in t.items()]),
                          "mean_mm": math.fsum(t.values())/len(t) if t else None} for n, t in daily.items()},
            "mae_3h_mm": {n: math.fsum(error_3h(k, x) for k, x in t.items())/len(t) if t else None for n, t in blocks.items()},
            "primary": primary,
            "primary_result": "UNKNOWN" if not enough or None in limits else "MET" if all(x[1] < 0 for x in limits) else "NOT_MET",
            "secondary": {**{f"24h {b}": against(daily, error, b) for b in ("PREVIOUS_24H", "DEGREE_DAY", "INSTANT", "CALONNE_SMALL", "CALONNE_LARGE", "CALONNE_COLD")},
                          **{f"3h {b}": against(blocks, error_3h, b) for b in ("FIXED_1E-4", "FIXED_1E-2", "PREVIOUS_24H", "CALONNE_SMALL", "CALONNE_LARGE")}}}


def evaluate(rows, chosen):
    index = {utc(t): i for i, (t, _) in enumerate(rows)}
    jobs, targets, rejected = [], {}, []
    for w in chosen:
        i, key = index[w["start_utc"]], {"start_utc": w["start_utc"], "year": w["year"]}
        try:
            seq, lead, before, during = window(rows, i)
        except ValueError as exc:
            rejected.append({**key, "reason": str(exc)})
            continue
        j = i-lead
        rho, _ = melt.density(rows[max(0, j-21*48-1):j+1], rows[j][0])
        t = targets[w["start_utc"]] = {**target(rows, i, seq, lead, before, during), "year": w["year"], "density_kg_m3": rho}
        jobs += [(key, seq, lead, rho, t["state"], law) for law in RUNS]
    with ProcessPoolExecutor() as pool:
        runs = list(pool.map(job, jobs, chunksize=1))
    return {"summary": compare(runs, targets, len(chosen)), "rejected": rejected, "targets": targets, "runs": runs}


def causes(rows, chosen):
    """One change at a time from the nivo_h11_melt set-up: no spin-up, observed depth, RIPE at 5 or 10 % water."""
    index = {utc(t): i for i, (t, _) in enumerate(rows)}
    for ksat, wet in ((1e-4, .05), (1e-4, .1), (1e-3, .05), (1e-2, .05)):
        total = []
        for w in chosen:
            i = index[w["start_utc"]]
            seq = admit(rows[i:i+49])
            rho, _ = melt.density(rows[max(0, i-21*48-1):i+1], rows[i][0])
            column = [{**x, "enthalpy_j_m2": x["mass_kg_m2"]*wet*LF} for x in melt.column(seq[0][1]["HS"], rho, "RIPE", False)]
            run = replay(seq, column, melt.PROTOCOL["albedo"], PROTOCOL["variant"], melt.solid,
                         routing=lambda x, dt, *, cos_slope=1., k=ksat: hydraulic(x, dt, ksat=k, cos_slope=cos_slope))
            total.append(run["points"][-1]["runoff_mm"] if run["complete"] else None)
        done = [x for x in total if x is not None]
        print("CAUSE", ksat, wet, "completed", len(done), "mean_mm", math.fsum(done)/len(done), flush=True)


def fingerprints():
    """Hash of every project module loaded by this script, so no dependency can be forgotten."""
    here = Path(__file__).resolve().parent
    files = {Path(m.__file__).resolve() for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
    return {f.name: sha(f.read_bytes()) for f in sorted(files) if f.parent == here}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("causes", "seen", "select", "evaluate"))
    p.add_argument("--archive", required=True)
    p.add_argument("--receipts", nargs=2, default=(None, None))
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.mode != "causes" and a.out is None:
        p.error("--out required")
    raw = source(a.archive)
    rows = observations(raw)[2]
    manifest = None if a.mode == "select" else json.loads((MANIFEST if a.mode == "evaluate" else melt.WINDOWS).read_text(encoding="utf-8"))
    if manifest and manifest["source_member_sha256"] != sha(raw):
        raise ValueError("frozen source identity")
    if a.mode == "causes":
        causes(rows, manifest["windows"])
        return 0
    if a.mode == "select":
        used = used_windows(raw, a.receipts)
        chosen, inventory = choose(rows, used)
        out = {"schema": "nivo-runoff-windows/2", "source_member_sha256": sha(raw), "protocol": PROTOCOL,
               "code_sha256": fingerprints(), "excluded_windows": len(used), "inventory": inventory, "windows": chosen}
        print("SELECTED", len(chosen), json.dumps(inventory))
    else:
        if a.mode == "evaluate" and (manifest["protocol"] != PROTOCOL or manifest["code_sha256"] != fingerprints()):
            raise ValueError("protocol or code changed after freezing the windows")
        out = {"schema": "nivo-h11-drainage/2", "mode": a.mode, "protocol": PROTOCOL, **evaluate(rows, manifest["windows"]),
               "operational": False, "physical_validation": False, "ledger_eligible": False,
               "limitations": ["Observed forcing at one station; not a forecast.", "Equivalent-sphere radius is assumed, not measured.",
                   "Matrix flow only: no preferential flow, capillarity or lateral losses.",
                   "Initial wetness is inferred from earlier runoff, never observed in the snow.",
                   "A better 24 h sum than FIXED_1E-4 only shows that fast drainage is needed; the 3 h test is the one about the law."]}
        t = out["targets"].values()
        print("DEGREE_DAY_FACTOR", math.fsum(x["observed_mm"]-x["rain_mm"] for x in t)/math.fsum(x["degree_days"] for x in t))
        print("REJECTED", json.dumps(out["rejected"]))
        print("SUMMARY", json.dumps(out["summary"]))
        for r in out["runs"]:
            print("RUN", json.dumps({**{k: v for k, v in r.items() if k != "runoff_3h_mm"},
                                     **{k: out["targets"][r["start_utc"]][k] for k in ("observed_mm", "previous_mm", "state", "initial_hs_m")}}))
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(out, f, indent=1, allow_nan=False)
        f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
