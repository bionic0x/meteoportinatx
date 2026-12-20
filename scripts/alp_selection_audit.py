"""Offline selection audit for strict M2 and the 1650 m shadow.

No provider access, training, operational corrections or ledger writes.
Expected keys are supplied by the frozen campaign inventory, not inferred
from successful forecasts. An observation is eligible only with explicit
V QC, a finite target and a mature receipt available at the audit cutoff.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import isfinite, sqrt
from statistics import mean

METHODS = ("M0", "M1", "M2", "M2_1650", "M3")
H = timedelta(hours=1)


def finite(v):
    return type(v) in (int, float) and isfinite(v)


def utc(t):
    return isinstance(t, datetime) and t.tzinfo is not None and t.utcoffset() == timedelta(0)


def key(station, start):
    if (not isinstance(station, str) or not station or not utc(start)
            or start.minute or start.second or start.microsecond):
        raise ValueError("invalid station/hour key")
    return station, start


def target_status(row, cutoff):
    if not finite(row.get("target")):
        return "TARGET_MISSING"
    if row.get("qc") != "V":
        return "QC_NOT_CERTIFIED"
    received = row.get("qc_received")
    if not utc(received) or received > cutoff:
        return "QC_RECEIPT_UNAVAILABLE"
    if received < row["start"] + 49*H:
        return "NOT_MATURE"
    return "ELIGIBLE"


def category(row):
    if row is None:
        return "FORECAST_ROW_MISSING"
    if finite(row.get("M2")):
        return "STRICT_AVAILABLE"
    if finite(row.get("M2_1650")):
        return "SHADOW_ONLY"
    return "BOTH_REJECTED"


def metrics(errors):
    return ({"mae": mean(map(abs, errors)), "bias": mean(errors),
             "rmse": sqrt(mean(x*x for x in errors))} if errors else None)


def summarize(population, cutoff):
    existing = [r for r in population if r is not None]
    statuses = Counter(target_status(r, cutoff) for r in existing)
    statuses["FORECAST_ROW_MISSING"] = len(population)-len(existing)
    observed = [r for r in existing if target_status(r, cutoff) == "ELIGIBLE"]
    pairs = [r for r in observed if all(finite(r.get(k)) for k in ("M0", "M1"))]
    common = [r for r in observed if all(finite(r.get(k)) for k in METHODS)]
    return {"expected": len(population), "present": len(existing),
            "available": {k: sum(finite(r.get(k)) for r in existing) for k in METHODS},
            "target_states": dict(statuses), "eligible_targets": len(observed),
            "baseline_common_n": len(pairs),
            "baseline": {k: metrics([r[k]-r["target"] for r in pairs]) for k in ("M0", "M1")},
            "all_methods_common_n": len(common),
            "all_methods": {k: metrics([r[k]-r["target"] for r in common]) for k in METHODS}}


def audit(rows, expected_keys, cutoff):
    """Report strict rejects (including shadow recovery) on fixed inventory.

    All scores use common support within each stratum. A difference of errors
    between strata is descriptive and is not a causal or significance test.
    The input adapter must independently certify target QC and provenance.
    """
    if not utc(cutoff):
        raise ValueError("UTC cutoff required")
    expected = [key(*k) for k in expected_keys]
    if len(set(expected)) != len(expected):
        raise ValueError("duplicate expected hour")
    allowed = set(expected)
    index = {}
    for r in rows:
        k = key(r["station"], r["start"])
        issued = r.get("issued")
        if (k not in allowed or k in index or not utc(issued)
                or not issued < r["start"] or issued > cutoff):
            raise ValueError("invalid or duplicate prospective row")
        index[k] = r
    populations = defaultdict(list)
    for k in expected:
        populations[k[0]].append(index.get(k))
    def detail(population):
        groups = {c: [] for c in ("STRICT_AVAILABLE", "SHADOW_ONLY", "BOTH_REJECTED",
                                  "FORECAST_ROW_MISSING")}
        for r in population:
            groups[category(r)].append(r)
        strict_rejected = groups["SHADOW_ONLY"]+groups["BOTH_REJECTED"]
        accepted = summarize(groups["STRICT_AVAILABLE"], cutoff)
        rejected = summarize(strict_rejected, cutoff)
        contrast = {}
        for m in ("M0", "M1"):
            a, b = accepted["baseline"][m], rejected["baseline"][m]
            contrast[m] = b["mae"]-a["mae"] if a is not None and b is not None else None
        return {"total": summarize(population, cutoff),
                "groups": {k: summarize(v, cutoff) for k,v in groups.items()},
                "strict_rejected": rejected,
                "rejected_minus_accepted_mae": contrast,
                "both_rejected_reported_reasons": dict(Counter(
                    str(r.get("reason") or "UNSPECIFIED") for r in groups["BOTH_REJECTED"])),
                "selection_bias_established": False}
    return {"overall": detail([index.get(k) for k in expected]),
            "by_station": {s: detail(v) for s,v in sorted(populations.items())},
            "ledger_eligible": False, "operational": False}
