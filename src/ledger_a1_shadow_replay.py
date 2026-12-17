"""Offline A1 temperature bias experiment. No production imports or weight writes.

Input: two independently restored A1 matching snapshots and the actual publication
UTC of the training archive. Caller must verify archive provenance externally.
This is chronological retrospective replay, NOT a pre-issued shadow forecast.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import timedelta

from ledger_a1_scoring import amount, finite, lead_bin, score, utc

MIN_WINDOWS = 30
MIN_DAYS = 10
MAX_CORRECTION_C = 2.0
BASE = "provider_downscaled"


def digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def altitude(row):
    loc = row["observation"].get("observed_location")
    if not isinstance(loc, list) or len(loc) != 3 or not all(finite(v) for v in loc):
        raise ValueError("missing observed location")
    return loc[2]


def band(z):
    return ("<1000m" if z < 1000 else "1000-1500m" if z < 1500 else
            "1500-2000m" if z < 2000 else "2000-2500m" if z < 2500 else "2500m+")


def key(row):
    return (row["model"], row["station_id"], lead_bin(row["lead_hours"]), band(altitude(row)))


def unique_groups(rows):
    groups = defaultdict(dict)
    for row in rows:
        k = key(row)
        window = (utc(row["valid_from"]), utc(row["valid_to"]))
        rank = (utc(row["published_at"]), utc(row["run_requested_at"]), row["pair_id"])
        old = groups[k].get(window)
        if old is None or rank < old[0]:
            groups[k][window] = (rank, row)
    return {k: [items[w][1] for w in sorted(items)] for k, items in groups.items()}


def temperature_rows(snapshot):
    return [r for r in snapshot["pairs"] if r["variable"] == "temperature_c" and r["track"] == "ALIGNED"]


def replay(training, evaluation, training_published_at):
    # Reuse the canonical matching-snapshot validation (QC, 48 h maturity,
    # publication-before-window, duplicate identities, common variant coverage).
    score(training)
    score(evaluation)
    frozen = utc(training_published_at)
    if not utc(training["as_of"]) <= frozen < utc(evaluation["as_of"]):
        raise ValueError("training snapshot publication chronology")
    train = temperature_rows(training)
    for r in train:
        acquired = utc(r["observation"]["source_acquired_at"])
        if not utc(r["valid_to"]) <= acquired <= frozen:
            raise ValueError("training observation unavailable at freeze")
    candidates = temperature_rows(evaluation)
    # Strictly after freeze at RUN REQUEST, not merely valid time or download.
    eligible = [r for r in candidates if utc(r["run_requested_at"]) > frozen]
    tg, eg = unique_groups(train), unique_groups(eligible)
    groups = []
    for k, rows in sorted(eg.items()):
        model, station, lead, elevation = k
        history = tg.get(k, [])
        days = len({utc(r["valid_from"]).date() for r in history})
        entry = {"model": model, "station_id": station, "lead_bin": lead,
                 "altitude_band": elevation, "regime": "UNKNOWN",
                 "training_unique_windows": len(history), "training_utc_days": days,
                 "evaluation_unique_windows": len(rows),
                 "correction_c": None, "metrics": None,
                 "status": "INSUFFICIENT_TRAINING"}
        # Reject changing instrument coordinates rather than silently pooling.
        locations = {tuple(r["observation"]["observed_location"]) for r in history + rows}
        if len(locations) != 1:
            entry["status"] = "LOCATION_NOT_STABLE"
        elif len(history) >= MIN_WINDOWS and days >= MIN_DAYS:
            bias = amount(history, BASE)["bias"]
            correction = max(-MAX_CORRECTION_C, min(MAX_CORRECTION_C, -bias))
            corrected = [dict(r, variants=dict(r["variants"], shadow=r["variants"][BASE]+correction))
                         for r in rows]
            entry.update(status="EXPERIMENTAL_REPLAY", correction_c=correction,
                         metrics={"raw_provider": amount(rows, "raw_provider"),
                                  BASE: amount(rows, BASE),
                                  "shadow": amount(corrected, "shadow")},
                         evaluation_pair_ids=[r["pair_id"] for r in rows])
        groups.append(entry)
    return {"kind": "A1_EXPERIMENTAL_TEMPERATURE_SHADOW_REPLAY", "schema": 1,
            "training_sha256": digest(training), "evaluation_sha256": digest(evaluation),
            "training_archive_published_at": training_published_at,
            "training_as_of": training["as_of"], "evaluation_as_of": evaluation["as_of"],
            "publication_attested_by_this_module": False,
            "policy": {"min_windows": MIN_WINDOWS, "min_utc_days": MIN_DAYS,
                       "max_absolute_correction_c": MAX_CORRECTION_C,
                       "deduplication": "first published per station/model/lead/observation window"},
            "excluded_pre_freeze_runs": len(candidates)-len(eligible), "groups": groups,
            "status": ("EXPERIMENTAL_REPLAY" if any(g["metrics"] is not None for g in groups)
                       else "NO_ELIGIBLE_CALIBRATION"),
            "probabilistic_metrics": {"CRPS": None, "Brier": None, "BSS": None},
            "independent_events": None, "meteorological_skill_verified": False,
            "campaign_started": False, "operational_weights_changed": False}
