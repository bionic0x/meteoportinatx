"""NIVO 08–14: experimental independent contracts, never operational warnings."""
import math
from datetime import datetime
from collections import defaultdict


def finite(x):
    return type(x) in (float, int) and math.isfinite(x)


def utc(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() is None or t.utcoffset().total_seconds() != 0:
        raise ValueError("explicit UTC required")
    return t


def digest(s):
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def bulletin_inventory(obj, source_sha, retrieval_utc, *, provenance=None):
    """CAAMLv6 JSON subset; preserve all source fields, no new danger level."""
    if not digest(source_sha):
        raise ValueError("original hash required")
    captured = utc(retrieval_utc)
    out = []
    seen = set()
    for b in obj["bulletins"]:
        ident = b["bulletinID"]
        if not isinstance(ident, str) or not ident or ident in seen:
            raise ValueError("duplicate or missing bulletin")
        seen.add(ident)
        start = utc(b["validTime"]["startTime"])
        end = utc(b["validTime"]["endTime"])
        issued = utc(b["publicationTime"])
        if start >= end or issued > captured or issued >= end:
            raise ValueError("invalid bulletin chronology")
        if not b.get("regions") or not b.get("dangerRatings"):
            raise ValueError("missing region/rating")
        native_source = b.get("source")
        if not native_source and (
            not isinstance(provenance, dict)
            or not provenance.get("issuer")
            or not isinstance(provenance.get("url"), str)
            or not provenance["url"].startswith("https://")
            or provenance.get("sha256") != source_sha
        ):
            raise ValueError("missing source provenance")
        out.append({"bulletin_id": ident, "publication_time": b["publicationTime"],
                    "valid_time": b["validTime"], "source": native_source,
                    "retrieval_provenance": provenance,
                    "regions": b["regions"], "danger_ratings": b["dangerRatings"],
                    "avalanche_problems": b.get("avalancheProblems"),
                    "temporal_status": "WITHIN_VALIDITY" if start <= captured < end else "OUTSIDE_VALIDITY",
                    "original_sha256": source_sha, "schema_validated": False,
                    "operational": False})
    return out


def drift_step(mass, area, edges, dt):
    """Prescribed transport potentials kg/s; conservative finite-volume shadow.
    No claimed wind-to-flux calibration. All outgoing edges share donor cap.
    """
    if not finite(dt) or dt <= 0 or set(mass) != set(area):
        raise ValueError("bad geometry or interval")
    if any(not finite(mass[k]) or mass[k] < 0 or not finite(area[k]) or area[k] <= 0 for k in mass):
        raise ValueError("bad state")
    available = {k: mass[k] * area[k] for k in mass}
    requested = defaultdict(float)
    for donor, receiver, rate in edges:
        if donor not in mass or receiver not in mass or donor == receiver or not finite(rate) or rate < 0:
            raise ValueError("bad edge")
        requested[donor] += rate * dt
    delta = dict.fromkeys(mass, 0.)
    for donor, receiver, rate in edges:
        scale = min(1., available[donor] / requested[donor]) if requested[donor] else 0.
        amount = rate * dt * scale
        delta[donor] -= amount
        delta[receiver] += amount
    new = {k: max(0., available[k] + delta[k]) / area[k] for k in mass}
    error = math.fsum(new[k] * area[k] - available[k] for k in mass)
    return {"swe_kg_m2": new, "mass_error_kg": error, "operational": False}


def ros_interval(prior_swe, rain_mm, rain_temp_c, *, exact_support, phase_verified):
    """Rain input and sensible heat only; not runoff or avalanche prediction."""
    vals = (prior_swe, rain_mm, rain_temp_c)
    if not all(finite(v) for v in vals) or min(vals) < 0 or not exact_support or not phase_verified:
        return {"status": "UNKNOWN", "runoff_mm": None}
    return {"status": "ROS_INPUT" if prior_swe > 0 and rain_mm > 0 else "NOT_DETECTED",
            "rain_mm": rain_mm, "rain_heat_j_m2": rain_mm * 4186 * rain_temp_c,
            "runoff_mm": None, "operational": False}


def community_gate(row):
    """Do not harvest personal reports; require authorized source and independent QC."""
    fields = ("value", "lat", "lon", "elevation_m")
    if (row.get("permission") != "VERIFIED" or row.get("qc") != "PASS"
            or not digest(row.get("original_sha256")) or not all(finite(row.get(k)) for k in fields)
            or not -90 <= row["lat"] <= 90 or not -180 <= row["lon"] <= 180
            or not row.get("station_id") or not row.get("unit")):
        return "UNKNOWN"
    if utc(row["observed_utc"]) > utc(row["available_utc"]):
        return "UNKNOWN"
    return "AUXILIARY_ONLY"


def surface_state(ts_c, liquid_fraction, *, refrozen, recent_snow, grooming_known):
    """Provisional physical states; no piste safety/opening or quality ranking."""
    if (not finite(ts_c) or not finite(liquid_fraction) or not -50 <= ts_c <= 0
            or not 0 <= liquid_fraction <= 1 or type(refrozen) is not bool
            or type(recent_snow) is not bool):
        return {"state": "UNKNOWN", "ski_quality": None}
    if liquid_fraction > 0 and ts_c < -.1:
        return {"state": "UNKNOWN", "ski_quality": None}
    if liquid_fraction >= .08:
        state = "WET_HIGH_LWC"
    elif liquid_fraction > 0:
        state = "MOIST"
    elif refrozen:
        state = "REFROZEN_CANDIDATE"
    elif recent_snow:
        state = "RECENT_DRY_SNOW"
    else:
        state = "DRY_OTHER"
    return {"state": state, "grooming_known": grooming_known is True,
            "ski_quality": None, "operational": False}


def climatology(rows, expected_years):
    """One value per year/stratum; model climate remains model climate."""
    years = set(expected_years)
    if not years:
        raise ValueError("empty reference period")
    groups = defaultdict(dict)
    for r in rows:
        key = (r["source_version"], r["massif"], r["elevation_m"], r["aspect_deg"],
               r["slope_deg"], r["variable"], r["unit"], r["period"])
        y = r["year"]
        if y not in years or y in groups[key]:
            raise ValueError("duplicate or out-of-period annual value")
        groups[key][y] = r["value"] if finite(r["value"]) else None
    result = []
    for key, values in sorted(groups.items()):
        valid = sorted(v for v in values.values() if v is not None)
        def q(p):
            x = (len(valid) - 1) * p
            i = math.floor(x)
            return valid[i] + (x - i) * (valid[min(i + 1, len(valid) - 1)] - valid[i])
        result.append({"stratum": list(key), "coverage": len(valid)/len(years),
                       "n": len(valid), "p10": q(.1) if valid else None,
                       "p50": q(.5) if valid else None, "p90": q(.9) if valid else None,
                       "classification": "MODEL_CLIMATOLOGY", "spatial_downscaling": False})
    return result


def opportunity(intervals, threshold_c, *, delta_tw_c=0.):
    """Prescribed wet-bulb perturbation sensitivity, not future climate projection."""
    if not all(finite(x) for x in (threshold_c, delta_tw_c)):
        raise ValueError("bad threshold")
    total = known = eligible = 0.
    previous = None
    for r in intervals:
        start, end = utc(r["start"]), utc(r["end"])
        if end <= start or previous is not None and start < previous:
            raise ValueError("overlap or invalid support")
        if previous is not None:
            total += (start - previous).total_seconds()/3600
        h = (end - start).total_seconds()/3600
        total += h
        previous = end
        if finite(r.get("tw_c")):
            known += h
            if r["tw_c"] + delta_tw_c <= threshold_c:
                eligible += h
    return {"planned_hours": total, "known_hours": known, "eligible_hours": eligible,
            "coverage": known/total if total else 0., "production_m3": None,
            "scenario": "PRESCRIBED_TW_SENSITIVITY", "operational": False}
