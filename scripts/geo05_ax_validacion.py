"""AX-E5c: common-support verification, persistence and thermal contrast diagnostics."""
from datetime import datetime, timedelta
import math

import geo05_ax_forense as af
import geo05_ax_microclima as ax
import geo05_microclima as gm


def metrics(pairs):
    tp = sum(p and y for p, y in pairs)
    tn = sum(not p and not y for p, y in pairs)
    fp = sum(p and not y for p, y in pairs)
    fn = sum(not p and y for p, y in pairs)
    n = len(pairs)
    return {"n": n, "tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "accuracy": (tp+tn)/n if n else None,
            "balanced_accuracy": .5*(tp/(tp+fn)+tn/(tn+fp)) if tp+fn and tn+fp else None,
            "frequency_bias": (tp+fp)/(tp+fn) if tp+fn else None,
            "critical_success_index": tp/(tp+fp+fn) if tp+fp+fn else None}


def verification(observations, models, times):
    """Use exactly the same observed nights across all available models and persistence.
    D1/D3 persistence uses the completed night ending before the corresponding
    fixed-lead forecast window, conservatively one extra calendar day earlier.
    """
    out = {}
    for sid, station in observations.items():
        obs = station["policies"]["validated_only"]["nights"]
        forecasts = {m: af.summarize(rows[sid], station["point"], times)
                     for m, rows in models.items() if sid in rows and station["point"]}
        if not forecasts:
            continue
        out[sid] = {}
        for lead, days in (("archived_D1", 2), ("archived_D3", 4)):
            out[sid][lead] = {}
            for threshold in map(str, ax.THRESHOLDS):
                common = []
                for night, event in sorted(obs[threshold].items()):
                    y = event["event"]
                    pred = {m: f[lead]["nights"][threshold].get(night, {}).get("event")
                            for m, f in forecasts.items()}
                    prev = (datetime.fromisoformat(night)-timedelta(days=days)).date().isoformat()
                    persistence = obs[threshold].get(prev, {}).get("event")
                    if y is not None and all(p is not None for p in pred.values()):
                        common.append((night, y, pred, persistence))
                shared = [r for r in common if r[3] is not None]
                out[sid][lead][threshold] = {
                    "common_nights": [r[0] for r in common],
                    "models": {m: metrics([(r[2][m], r[1]) for r in common]) for m in forecasts},
                    "persistence_matched_nights": [r[0] for r in shared],
                    "persistence": metrics([(r[3], r[1]) for r in shared]),
                    "models_on_persistence_support": {
                        m: metrics([(r[2][m], r[1]) for r in shared]) for m in forecasts},
                    "night_records": [{"night": n, "observed": y, "forecast": p, "persistence": b}
                                      for n,y,p,b in common],
                    "validated_skill": None}
    return out


def thermal_contrast(observations, times, low_id="09023002", high_id="09024004"):
    """Cross-valley temperature contrast, NOT proof of a vertical inversion."""
    low, high = observations.get(low_id), observations.get(high_id)
    if not low or not high or not low["point"] or not high["point"]:
        return None
    dz = high["point"]["elevation"] - low["point"]["elevation"]
    if dz <= 0:
        return None
    lo = low["policies"]["validated_only"]["temperature_c"]
    hi = high["policies"]["validated_only"]["temperature_c"]
    pairs = [{"time": t, "high_minus_low_c": b-a, "contrast_c_per_km": (b-a)*1000/dz}
             for t,a,b in zip(times,lo,hi) if ax.finite(a) and ax.finite(b)]
    return {"low": low["point"], "high": high["point"], "elevation_difference_m": dz,
            "paired_hours": len(pairs), "high_warmer_hours": sum(r["high_minus_low_c"] > 0 for r in pairs),
            "max_high_minus_low_c": max((r["high_minus_low_c"] for r in pairs), default=None),
            "pairs": pairs, "interpretation": "Spatial thermal contrast only; distinct valleys/exposures may differ."}
