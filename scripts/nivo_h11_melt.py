"""H11 on the 30 frozen WFJ melt windows (24 h, observed forcing). Protocol fixed before the first run.

Windows come from docs/datos/geo-obs/nivo-melt-windows-20261222.json; their counts are recomputed
from the pinned source and must match. Nothing is tuned here: a later change of parameters needs new
windows, because these stop being unseen once this has run.
"""
import argparse
import json
import math
import random
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from alp_surface_energy import CI, LF
from geo_obs_spatial_operator import sha
from geo_obs_wfj_positive import LOCAL, STEP, metric, observations, source
from geo_obs_wfj_sno_initializer import conductivity
from geo_obs_wfj_sno_nocturnal_shadow import sun
from geo_obs_wfj_state_sensitivity import valid
from nivo_h11_remesh import replay

WINDOWS = Path(__file__).resolve().parents[1]/"docs/datos/geo-obs/nivo-melt-windows-20261222.json"
PROTOCOL = {
    "variants": ["LEGACY", "MELT", "MELT_YEN"], "states": ["RIPE", "COLD"], "primary": ["MELT", "RIPE"],
    "albedo": "observed_sw", "rain_above_c": 1.2, "liquid_mass_fraction_ripe": .05, "cold_c": -5.,
    "density": "last same-label SWE_M/HS in the 21 days before the window, else fallback",
    "density_fallback_kg_m3": 450., "density_domain_kg_m3": [150., 600.], "cell_m": .05, "max_cells": 60,
    "metrics": "TSS RMSE and 24 h HS change on windows completed by every variant of the same state",
    "bootstrap": {"seed": 501, "replicates": 10000, "unit": "year"}}


def admit(rows):
    """Known radiometer night offset and RH roundoff only, as in the 144 h replay; otherwise reject."""
    out, changes = [], 0
    for t, raw in rows:
        v = dict(raw)
        if v["ISWR"] is not None and -4 <= v["ISWR"] < 0 and sun(t) < 0:
            v["ISWR"] = 0.
            changes += 1
        if v["RH"] is not None and 1 < v["RH"] <= 1.005:
            v["RH"] = 1.
            changes += 1
        if not valid(v) or v["HS"] is None:
            raise ValueError("unadmitted forcing")
        out.append((t, v))
    return out, changes


def check(window, seq):
    """The frozen counts must be reproduced from the source; otherwise the window is another one."""
    after = [v for _, v in seq[1:]]
    warm = [v for v in after if v["TA"] > 273.15]
    got = {"positive_lysi_labels": sum(v["LYSI"] > 0 for v in after), "above_freezing_ta_labels": len(warm),
           "psum_label_sum_mm": math.fsum(v["PSUM"] for v in after),
           "warm_psum_label_sum_mm": math.fsum(v["PSUM"] for v in warm), "initial_hs_m": seq[0][1]["HS"]}
    if any(abs(got[k]-window[k]) > 1e-6 for k in got):
        raise ValueError("window does not match its frozen description")


def density(rows, start):
    """Observed bulk density before the window; the target is never read."""
    low, high = PROTOCOL["density_domain_kg_m3"]
    for t, v in reversed([x for x in rows if start-timedelta(days=21) <= x[0] <= start]):
        if v["SWE_M"] is not None and v["HS"] is not None and v["HS"] >= .1 and low <= v["SWE_M"]/v["HS"] <= high:
            return v["SWE_M"]/v["HS"], t.isoformat()
    return PROTOCOL["density_fallback_kg_m3"], None


def column(hs, rho, state, legacy):
    parts = [.25, .75] if legacy else [1/n for n in [min(PROTOCOL["max_cells"], math.ceil(hs/PROTOCOL["cell_m"]))] for _ in range(n)]
    specific = PROTOCOL["liquid_mass_fraction_ripe"]*LF if state == "RIPE" else CI*PROTOCOL["cold_c"]
    return [{"mass_kg_m2": rho*hs*f, "depth_m": hs*f, "enthalpy_j_m2": rho*hs*f*specific,
             "conductivity_w_m_k": conductivity(rho)} for f in parts]


def solid(v):
    return 0. if v["TA"]-273.15 > PROTOCOL["rain_above_c"] else 1.


def job(args):
    window, seq, rho, state, variant = args
    key = {"start_utc": window["start_utc"], "year": window["year"], "class": window["class"],
           "state": state, "variant": variant}
    if seq is None:
        return {**key, "status": "UNADMITTED_FORCING", "complete": False}
    try:
        run = replay(seq, column(seq[0][1]["HS"], rho, state, variant == "LEGACY"), PROTOCOL["albedo"], variant, solid)
    except (ValueError, ArithmeticError) as exc:
        return {**key, "status": "UNKNOWN", "complete": False, "reason": f"{type(exc).__name__}: {exc}"[:200]}
    out = {**key, **{k: run[k] for k in ("status", "complete", "steps", "minimum_dt_seconds", "max_layers",
                                         "mass_residual", "energy_residual", "elapsed_seconds", "runoff_mm")}}
    if run["complete"]:
        p, first = run["points"], seq[0][1]
        out["tss_pairs"] = {x["utc"]: (x["skin_c"], x["observed_tss_c"]) for x in p
                            if x["skin_c"] is not None and x["observed_tss_c"] is not None}
        out["tss_labels_without_model"] = sum(x["skin_c"] is None and x["observed_tss_c"] is not None for x in p)
        out["initial_tss_c"] = None if first["TSS"] is None else first["TSS"]-273.15
        out["hs_change_m"] = p[-1]["hs_m"]-first["HS"]
        out["observed_hs_change_m"] = p[-1]["observed_hs_m"]-first["HS"]
        out["lysi_label_sum"] = math.fsum(x["lysi_label"] for x in p)
    return out


def interval(values_by_year):
    """Percentile interval of the mean, resampling whole years."""
    years = sorted(values_by_year)
    if len(years) < 5:
        return None
    rng = random.Random(PROTOCOL["bootstrap"]["seed"])
    n, means = PROTOCOL["bootstrap"]["replicates"], []
    for _ in range(n):
        drawn = [x for _ in years for x in values_by_year[rng.choice(years)]]
        means.append(math.fsum(drawn)/len(drawn))
    means.sort()
    return [means[int(.025*n)], means[int(.975*n)-1]]


def gain(groups):
    """Mean over windows and its by-year interval; negative means smaller error than the reference."""
    flat = [x for v in groups.values() for x in v]
    return {"windows": len(flat), "mean": math.fsum(flat)/len(flat) if flat else None, "ci95_by_year": interval(groups)}


def own_support(rows):
    """Every completed window of one variant against references that need no snow model."""
    done = [r for r in rows if r["complete"]]
    tss, thaw, hs = {}, {}, {}
    for r in done:
        pairs = list(r["tss_pairs"].values())
        if pairs:
            error = metric(pairs)["rmse"]
            thaw.setdefault(r["year"], []).append(error-metric([(0., o) for _, o in pairs])["rmse"])
            if r["initial_tss_c"] is not None:
                tss.setdefault(r["year"], []).append(error-metric([(r["initial_tss_c"], o) for _, o in pairs])["rmse"])
        hs.setdefault(r["year"], []).append(abs(r["hs_change_m"]-r["observed_hs_change_m"])-abs(r["observed_hs_change_m"]))
    every = [p for r in done for p in r["tss_pairs"].values()]
    return {"planned": len(rows), "completed": len(done), "tss": metric(every), "constant_0c_tss": metric([(0., o) for _, o in every]),
            "hs_change": metric([(r["hs_change_m"], r["observed_hs_change_m"]) for r in done]),
            "no_change_hs": metric([(0., r["observed_hs_change_m"]) for r in done]),
            "tss_labels_without_model": sum(r["tss_labels_without_model"] for r in done),
            "tss_rmse_minus_persistence_c": gain(tss), "tss_rmse_minus_constant_0c": gain(thaw),
            "abs_hs_error_minus_no_change_m": gain(hs)}


def summarize(runs, state, kind=None):
    rows = [r for r in runs if r["state"] == state and (kind is None or r["class"] == kind)]
    by = {}
    for r in rows:
        by.setdefault(r["start_utc"], {})[r["variant"]] = r
    common = {k: v for k, v in by.items() if len(v) == len(PROTOCOL["variants"]) and all(x["complete"] for x in v.values())}
    # Same labels for every variant: a label without model skin in one of them is dropped in all.
    labels = {k: set.intersection(*(set(x["tss_pairs"]) for x in v.values())) for k, v in common.items()}

    def pairs(r):
        return [q for t, q in r["tss_pairs"].items() if t in labels[r["start_utc"]]]
    out = {"planned": len(by), "common": len(common), "completed": {}, "variants": {},
           "own_support": {name: own_support([v[name] for v in by.values() if name in v]) for name in PROTOCOL["variants"]}}
    for name in PROTOCOL["variants"]:
        mine = [v[name] for v in by.values() if name in v]
        out["completed"][name] = sum(r["complete"] for r in mine)
        used = [v[name] for v in common.values()]
        out["variants"][name] = {
            "tss": metric([p for r in used for p in pairs(r)]),
            "hs_change": metric([(r["hs_change_m"], r["observed_hs_change_m"]) for r in used]),
            "runoff_mm_mean": math.fsum(r["runoff_mm"] for r in used)/len(used) if used else None}
    some = [v[PROTOCOL["variants"][0]] for v in common.values()]
    out["persistence_tss"] = metric([(r["initial_tss_c"], o) for r in some if r["initial_tss_c"] is not None for _, o in pairs(r)])
    out["no_change_hs"] = metric([(0., r["observed_hs_change_m"]) for r in some])
    out["lysi_label_sum_mean"] = math.fsum(r["lysi_label_sum"] for r in some)/len(some) if some else None
    out["window_difference_vs_legacy"] = {}
    for name in PROTOCOL["variants"][1:]:
        tss, hs = {}, {}
        for v in common.values():
            a, b = v[name], v["LEGACY"]
            if labels[a["start_utc"]]:
                tss.setdefault(a["year"], []).append(metric(pairs(a))["rmse"]-metric(pairs(b))["rmse"])
            hs.setdefault(a["year"], []).append(abs(a["hs_change_m"]-a["observed_hs_change_m"])-abs(b["hs_change_m"]-b["observed_hs_change_m"]))
        out["window_difference_vs_legacy"][name] = {"tss_rmse_c": gain(tss), "abs_hs_change_error_m": gain(hs)}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    manifest, raw = json.loads(WINDOWS.read_text(encoding="utf-8")), source(a.archive)
    if sha(raw) != manifest["source_member_sha256"] or len(manifest["windows"]) != 30:
        raise ValueError("frozen selection identity")
    rows = observations(raw)[2]
    index = {t: i for i, (t, _) in enumerate(rows)}
    jobs, windows = [], []
    for w in manifest["windows"]:
        start = datetime.fromisoformat(w["start_utc"]).astimezone(LOCAL).replace(tzinfo=None)
        i = index[start]
        native = rows[i:i+49]
        if len(native) != 49 or any(y[0]-x[0] != STEP for x, y in zip(native, native[1:])):
            raise ValueError("window support")
        check(w, native)
        rho, stamp = density(rows[max(0, i-21*48-1):i+1], start)
        try:
            seq, changes = admit(native)
        except ValueError:
            seq, changes = None, None  # stays planned and counts as incomplete
        windows.append({**w, "density_kg_m3": rho, "density_label_local": stamp, "forcing_adjustments": changes,
                        "daylight_labels": sum(v["ISWR"] >= 50 for _, v in native),
                        "daylight_labels_with_fixed_albedo": sum(v["ISWR"] >= 50 and not (v["OSWR"] is not None and 0 <= v["OSWR"] <= v["ISWR"]) for _, v in native)})
        jobs += [(w, seq, rho, state, variant) for state in PROTOCOL["states"] for variant in PROTOCOL["variants"]]
    with ProcessPoolExecutor() as pool:
        runs = list(pool.map(job, jobs, chunksize=2))
    summary = {s: {"ALL": summarize(runs, s), **{k: summarize(runs, s, k) for k in ("DRY_MELT_CANDIDATE", "WARM_PRECIP_CANDIDATE")}}
               for s in PROTOCOL["states"]}
    report = {"schema": "nivo-h11-melt/1", "protocol": PROTOCOL, "source_sha256": sha(raw), "windows": windows,
              "summary": summary, "runs": runs, "operational": False, "physical_validation": False, "ledger_eligible": False,
              "limitations": ["Observed forcing, not a forecast. Same station as earlier development work.",
                  "Initial temperature and wetness are assumed (RIPE or COLD), never observed.",
                  "LYSI accumulation semantics are unverified: runoff is descriptive, not a score.",
                  "LEGACY has no depth loss by melting: its depth contrast is structural, not skill. No-change is the reference.",
                  "MELT changes mesh, settling, melt geometry and surface closure at once: gains cannot be attributed to one.",
                  "Intervals are not adjusted for multiplicity and there is no pre-set success criterion.",
                  "Reflected radiation is replaced by albedo 0.8 below 50 W/m2 or when the observation is not usable.",
                  "Precipitation phase is a 1.2 C threshold, not an observation. Zero basal flux."]}
    with a.out.open("x") as f:
        json.dump(report, f, allow_nan=False)
        f.write("\n")
    print("FIXED_ALBEDO_DAYLIGHT", sum(w["daylight_labels_with_fixed_albedo"] for w in windows), "of", sum(w["daylight_labels"] for w in windows))
    print("DENSITY", sum(w["density_label_local"] is not None for w in windows), "observed of", len(windows))
    for state, groups in summary.items():
        for kind, value in groups.items():
            print("SUMMARY", state, kind, json.dumps(value))
    for r in runs:
        print("RUN", json.dumps({k: v for k, v in r.items() if not k.endswith("_pairs")}))
    return 0  # An incomplete trajectory is a result (UNKNOWN), counted above; only a broken input fails.


if __name__ == "__main__":
    raise SystemExit(main())
