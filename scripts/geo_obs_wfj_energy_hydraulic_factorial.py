"""Retrospective WFJ March30 2x2 sensitivity; observed optics are not forecasts."""
import argparse
from datetime import datetime, timedelta
import json
import math
from pathlib import Path

import geo_obs_wfj_march_energy_coupled as e
import geo_obs_wfj_spring_preferential as p
import geo_obs_wfj_sno_initializer as s
import geo_obs_wfj_march_radiation_instruments as r
import geo_obs_wfj_dual_domain_march as d


def optics(seq):
    """Use observed SW difference at admissible daylight labels only.
    Low-light or invalid reflected radiation retains the fixed .8 hypothesis.
    Interpolate absorbed flux, not an instantaneous albedo ratio.
    """
    values = {}
    counts = {"observed": 0, "fixed_low_light_or_invalid": 0}
    for t, v in seq:
        sw, reflected = v["ISWR"], v["OSWR"]
        if sw is None or not math.isfinite(sw) or sw < 0:
            raise ValueError("unadmitted incident shortwave")
        if (sw >= 50 and reflected is not None and math.isfinite(reflected)
                and 0 <= reflected <= sw and v["HS"] is not None and v["HS"] > 5):
            absorbed = sw-reflected
            counts["observed"] += 1
        else:
            absorbed = .2*sw
            counts["fixed_low_light_or_invalid"] += 1
        values[s.utc(t)] = absorbed
    return values, counts


def factorial(v):
    return {"energy": v["E1"]-v["E0"], "hydraulics": v["E2"]-v["E0"],
            "interaction": v["E3"]-v["E2"]-v["E1"]+v["E0"]}


def run(previous, raw, files):
    profile = next(x for x in previous["profiles"] if x["date"] == "20170330")
    state = profile["states"][0]
    if s.sha(files[profile["member"]]) != state["sha256"]:
        raise ValueError("initial profile identity")
    initial = state["layers"]
    start = datetime.fromisoformat(state["fixed_utc_plus_one_label"])
    end = start+timedelta(days=1)
    _, _, rows = s.observations(raw)
    left = max(t for t, _ in rows if t <= start)
    right = min(t for t, _ in rows if t >= end)
    seq = [(t, v) for t, v in rows if left <= t <= right]
    if len(seq) != 50 or any(v["PSUM"] != 0 for _, v in seq):
        raise ValueError("frozen zero-precipitation bracket")
    if any(b[0]-a[0] != s.STEP for a, b in zip(seq, seq[1:])):
        raise ValueError("noncontiguous bracket")
    shadow, _, audit = r.night_possible(seq)
    shortwave, counts = optics(shadow)
    runs = {}
    for name, variable, preferential in (("E0", False, False), ("E1", True, False),
                                         ("E2", False, True), ("E3", True, True)):
        params = d.CASES["PREFERENTIAL_ISOLATED" if preferential else "MATRIX_CONTROL"]
        runs[name] = e.replay(shadow, start, initial, params, name,
                              hydraulic_step=p.router(preferential, 1800. if preferential else None, 1., []),
                              diagnostic_fn=p.endpoint,
                              shortwave_absorbed=shortwave if variable else None)
    maps = {k: {v["utc"]: v for v in q["points"] if v["observed_tss_c"] is not None
                and v["radiance_equivalent_skin_c"] is not None} for k, q in runs.items()}
    common = sorted(set.intersection(*(set(m) for m in maps.values())))
    scores = {k: s.metric([(m[t]["radiance_equivalent_skin_c"], m[t]["observed_tss_c"])
                           for t in common]) for k, m in maps.items()}
    persistence = seq[0][1]["TSS"]-273.15
    scores["persistence"] = s.metric([(persistence, maps["E0"][t]["observed_tss_c"]) for t in common])
    drain = {k: math.fsum(m[common[-1]]["runoff_mm_by_domain"]) for k, m in maps.items()} if common else None
    return {"schema": "wfj-energy-hydraulic-factorial/1", "source_sha256": s.sha(raw),
            "initial_profile_sha256": state["sha256"], "optical_support": counts,
            "night_extra_audit_count": len(audit), "common_labels": len(common),
            "common_last_utc": common[-1] if common else None, "tss_scores": scores,
            "drainage_mm_at_common_endpoint": drain,
            "drainage_factorial_mm": factorial(drain) if drain else None,
            "runs": {k: {f: q[f] for f in ("status", "elapsed_seconds", "thermal_steps",
                       "hydraulic_substeps", "mass_residual", "energy_residual")} for k,q in runs.items()},
            "operational": False, "physical_validation": False, "ledger_eligible": False,
            "limitations": ["Retrospective observed radiation conditioning, not forecast skill.",
                            "Low-light/invalid optical labels retain fixed absorption 0.2.",
                            "Preferential route includes lateral exchange and 1800s capture, not calibrated.",
                            "No LYSI timing or effective footprint certification; no drainage skill score."]}


def self_test():
    q = datetime(2017, 3, 30, 12)
    values, counts = optics([(q, {"ISWR": 100., "OSWR": 70., "HS": 100.}),
                             (q+timedelta(minutes=30), {"ISWR": 20., "OSWR": 10., "HS": 100.})])
    assert list(values.values()) == [30., 4.]
    assert counts == {"observed": 1, "fixed_low_light_or_invalid": 1}
    assert factorial({"E0": 1., "E1": 3., "E2": 4., "E3": 8.}) == {
        "energy": 2., "hydraulics": 3., "interaction": 2.}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive")
    parser.add_argument("--instruments")
    parser.add_argument("--previous")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
    else:
        if not args.out:
            parser.error("--out required")
        _, files = s.original(args.instruments)
        report = run(p.frozen(args.previous), s.source(args.archive), files)
        with args.out.open("x") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
        print(json.dumps(report, allow_nan=False))
