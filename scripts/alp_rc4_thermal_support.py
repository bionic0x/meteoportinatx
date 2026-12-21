"""Descriptive thermal support and common-sample metrics, offline only.

Caller must independently validate prospective publication and XEMA observations.
This module is not a matcher or a release gate.
"""
from collections import defaultdict
from datetime import datetime, timedelta
import math

BASE = ("raw", "fixed")
FULL = ("raw", "fixed", "vertical")
HOUR = timedelta(hours=1)


def finite(v):
    return type(v) in (int, float) and math.isfinite(v)


def utc(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC required")
    return t


def validate(rows):
    seen = set()
    for r in rows:
        if r["variable"] != "temperature_c":
            raise ValueError("temperature-only support")
        a, b = utc(r["valid_from"]), utc(r["valid_to"])
        run = utc(r.get("cycle_utc", r.get("cycle")))
        if "cycle" in r and utc(r["cycle"]) != run:
            raise ValueError("ambiguous cycle")
        if (b-a != HOUR or a < run or a.minute or a.second or a.microsecond
                or b.minute or b.second or b.microsecond):
            raise ValueError("invalid hourly interval or lead")
        model, station = r["model"], r["station"]
        if not isinstance(model, str) or not model or not isinstance(station, str) or not station:
            raise ValueError("missing forecast identity")
        key = (model, station, run, a)
        if key in seen:
            raise ValueError("duplicate forecast identity")
        seen.add(key)
        variants = r["variants"]
        if not isinstance(variants, dict) or set(variants)-set(FULL):
            raise ValueError("unknown variant")
        values = {k:v for k,v in variants.items() if finite(v)}
        lead = (a-run).total_seconds()/3600
        band = "0-24" if lead < 24 else "24-72" if lead < 72 else "72+"
        yield (model, station, band), (station, a), values, r


def group_id(key):
    return dict(zip(("model", "station", "lead_bin"), key))


def coverage(rows):
    """Denominator: supplied unique candidate records, not all requested hours."""
    groups = defaultdict(list)
    targets = set()
    for key, target, values, _ in validate(rows):
        groups[key].append((target, values))
        targets.add(target)
    out = []
    for key, records in sorted(groups.items()):
        out.append({**group_id(key), "candidate_records": len(records),
                    "raw_fixed": sum(all(k in v for k in BASE) for _,v in records),
                    "all_three": sum(all(k in v for k in FULL) for _,v in records),
                    "unique_observation_targets": len({t for t,_ in records})})
    return {"schema":"alp-rc4-thermal-support/1", "groups":out,
            "candidate_records":sum(len(r) for r in groups.values()),
            "unique_observation_targets":len(targets),
            "denominator_basis":"supplied candidate records only; absent requested hours need separate inventory",
            "skill_verified":False,"operational_release_ready":False}


def metrics(rows):
    """Caller-supplied matched temperature records; descriptive, not attested."""
    groups = defaultdict(list)
    observations = {}
    for key, target, values, r in validate(rows):
        obs = r["observation"]["value"]
        if not finite(obs):
            raise ValueError("invalid matched observation")
        if target in observations and observations[target] != obs:
            raise ValueError("inconsistent observation for same target")
        observations[target] = obs
        groups[key].append((target, values, obs))

    def compare(records, names):
        eligible = [(t,v,o) for t,v,o in records if all(k in v for k in names)]
        n = len(eligible)
        stats = {}
        for name in names:
            errors = [v[name]-o for _,v,o in eligible]
            stats[name] = {"bias":math.fsum(errors)/n if n else None,
                           "mae":math.fsum(abs(e) for e in errors)/n if n else None,
                           "rmse":math.sqrt(math.fsum(e*e for e in errors)/n) if n else None}
        return {"n_common":n,"unique_observation_targets":len({t for t,_,_ in eligible}),
                "variants":stats}

    return {"schema":"alp-rc4-thermal-metrics/1",
            "groups":[{**group_id(k),"matched_input_records":len(r),
                       "raw_fixed_common":compare(r,BASE),
                       "all_three_common":compare(r,FULL)} for k,r in sorted(groups.items())],
            "unique_observation_targets":len(observations),
            "input_provenance":"caller-supplied matched records; not independently verified",
            "pressure_reference_verified":False,"skill_verified":False,
            "operational_release_ready":False,
            "note":"Do not compare errors between different supports; repeated cycles are correlated."}
