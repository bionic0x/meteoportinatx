"""Frozen physical-regime eligibility and retrospective common-support scoring.

No operational selector, calibration, blending, or future-observation feature.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re


def finite(value):
    return type(value) in (float, int) and math.isfinite(value)


def utc(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() is None or t.utcoffset().total_seconds() != 0:
        raise ValueError("UTC timestamp required")
    return t


def eligibility(row):
    """Inputs are caller-attested, frozen diagnostics, not calibrated evidence."""
    if row.get("schema") != "wfj-regime-input/1":
        raise ValueError("schema")
    if row.get("origin") != "FROZEN_MODEL_DIAGNOSTICS":
        raise ValueError("no future observation or retrospective selection")
    if not all(re.fullmatch(r"[a-f0-9]{64}", row.get(k, "")) for k in ("state_sha256", "forcing_sha256")):
        raise ValueError("state and forcing pins")
    issued, frozen, start, end = (utc(row[k]) for k in
                                 ("issued_utc", "frozen_utc", "valid_start_utc", "valid_end_utc"))
    if not issued <= frozen <= start < end:
        raise ValueError("forecast chronology")
    for k in ("snow_present", "bulk_state_valid", "layer_state_valid", "forcing_complete"):
        if type(row.get(k)) is not bool:
            raise ValueError("explicit boolean: " + k)
    liquid = row.get("initial_liquid_mm")
    if liquid is not None and (not finite(liquid) or liquid < 0):
        raise ValueError("liquid domain")
    precip, melt = row.get("precipitation_regime"), row.get("melt_risk")
    if precip not in ("NONE", "SOLID", "LIQUID", "MIXED", "UNKNOWN") or melt not in ("NO", "POSSIBLE", "UNKNOWN"):
        raise ValueError("unsupported diagnostic enum")
    h10 = h11 = False
    if not row["snow_present"]:
        regime = "NO_SNOW_ENGINE"
    elif not row["forcing_complete"] or liquid is None or precip == "UNKNOWN" or melt == "UNKNOWN":
        regime = "UNKNOWN_INCOMPLETE_SUPPORT"
    else:
        dry = liquid == 0 and precip == "NONE" and melt == "NO"
        regime = "DRY_SOLID_CANDIDATE" if dry else "PHASE_OR_PRECIPITATION_CANDIDATE"
        h10 = dry and row["bulk_state_valid"]
        # Explicit phase is a hypothesis; valid layer state and complete forcing
        # are necessary, never sufficient for integration or physical skill.
        h11 = row["layer_state_valid"]
    prior = row.get("prior_tss")
    persistence = False
    if prior is not None:
        t, retrieved = utc(prior["observed_utc"]), utc(prior["retrieved_utc"])
        max_age = row.get("persistence_max_age_seconds")
        if not finite(max_age) or max_age <= 0 or not finite(prior.get("temperature_c")):
            raise ValueError("explicit persistence support")
        if not t <= retrieved <= frozen:
            raise ValueError("future or unavailable observation")
        persistence = (start - t).total_seconds() <= max_age
    return {"schema": "wfj-regime-eligibility/1", "regime": regime,
            "conditional_candidates": [k for k, v in (("H10", h10), ("H11", h11)) if v],
            "persistence_baseline_available": persistence,
            "selected_model": None, "operational": False, "ledger_eligible": False,
            "physical_validation": False,
            "note": "Eligibility is not preference, runtime acceptance, or skill; no fallback to persistence as a warning."}


def score(points):
    seen = set()
    common = []
    counts = dict.fromkeys(("h11_c", "h10_c", "persistence_c", "obs_tss_c"), 0)
    for p in points:
        label = utc(p["utc"])
        if label in seen:
            raise ValueError("duplicate native label")
        seen.add(label)
        for k in counts:
            value = p.get(k)
            if value is not None and not finite(value):
                raise ValueError("invalid point")
            counts[k] += int(value is not None)
        if all(p.get(k) is not None for k in counts):
            common.append(p)
    scores = {}
    for k in ("h11_c", "h10_c", "persistence_c"):
        err = [p[k] - p["obs_tss_c"] for p in common]
        scores[k] = {"n": len(err), "mae": math.fsum(map(abs, err))/len(err) if err else None,
                     "rmse": math.sqrt(math.fsum(e*e for e in err)/len(err)) if err else None,
                     "bias": math.fsum(err)/len(err) if err else None}
    return {"native_labels_available": len(seen), "availability_counts": counts,
            "common_labels": [p["utc"] for p in common], "scores": scores,
            "status": "DESCRIPTIVE_ONLY" if common else "UNKNOWN_NO_COMMON_SUPPORT"}


def audit_original(path=None):
    # Frozen original receipt pin and exact ZIP SHA are verified by the
    # established reader; no acquisition or mutation of source observations.
    from geo_obs_wfj_spring_preferential import frozen, ART, ZIP, PIN
    doc = frozen(path)
    if any(doc.get(k) is not False for k in ("operational", "physical_validation", "ledger_eligible")):
        raise ValueError("shadow receipt scope")
    if [p["date"] for p in doc["profiles"]] != ["20170328", "20170330", "20170404"]:
        raise ValueError("predeclared episode set")
    episodes = []
    for p in doc["profiles"]:
        runs = [r for r in p["runs"] if r["state"] == 0 and r["mode"] == "GRAVITY"
                and r["phase_snow_fraction"] == 1 and r["dt_max"] == 30]
        if len(runs) != 1:
            raise ValueError("predeclared scenario identity")
        r = runs[0]
        q = score(r["points"])
        for k, value in q["scores"].items():
            old = r["common_h10_h11_persistence"][k]
            if old["n"] != value["n"] or any(not math.isclose(old[f],value[f],abs_tol=1e-10,rel_tol=0)
                                             for f in ("mae","rmse","bias") if value["n"]):
                raise ValueError("common support metric mismatch")
        episodes.append({"date": p["date"], "h11_status": r["status"], "h10_status": r["h10_status"],
                         "elapsed_seconds": r["elapsed_seconds"], **q})
    return {"schema": "wfj-regime-common-support-audit/1", "original_artifact": ART, "original_zip_sha256": ZIP,
            "original_receipt_sha256": PIN, "episodes": episodes,
            "scenario": "state 0 GRAVITY all-snow conditional phase dt30",
            "independent_prospective_validation": False, "pooled_scores": None,
            "physical_validation": False, "operational": False, "ledger_eligible": False,
            "limitations": ["Retrospective episodes from one site, not independent spatial holdouts.",
                            "H10 bulk temperature is a proxy for TSS; no radiometric equivalence asserted.",
                            "Abstentions retained, no score on missing or incompatible support.",
                            "This receipt does not evaluate the newer phase-remesh hypothesis."]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path)
    mode.add_argument("--audit-original", action="store_true")
    p.add_argument("--archive", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = eligibility(json.loads(a.input.read_text())) if a.input else audit_original(a.archive)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    result["sha256_receipt"] = hashlib.sha256(raw).hexdigest()
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, sort_keys=True, allow_nan=False)
        f.write("\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False))
