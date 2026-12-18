#!/usr/bin/env python3
"""Experimental, read-only single-run regional vertical availability probe."""
from __future__ import annotations

import hashlib
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alp_microclimate import MAX_GAP, column, finite, interpolate, vertical_evidence
from nwp_capture import COMPONENTES_DET, META_DET_URL

UTC = timezone.utc
MODELS = ("icon_eu", "meteofrance_arome_france_hd", "meteofrance_arome_france", "ecmwf_ifs025")
# The public model selector differs from the metadata dataset identifier.
PROBE_COMPONENTS = {**COMPONENTES_DET, "meteofrance_arome_france": ("meteofrance_arome_france0025",)}
POINTS = {"masella": (42.35, 1.9), "la_molina": (42.3361, 1.9405),
          "font_romeu": (42.5047, 2.0392), "arcalis": (42.6297, 1.4886)}
LEVELS = (1000, 925, 850, 800, 750, 700, 650, 600, 500)
FIELDS = ("temperature_2m", "dew_point_2m", "relative_humidity_2m", "surface_pressure") + tuple(
    f"{var}_{level}hPa" for level in LEVELS
    for var in ("temperature", "relative_humidity", "geopotential_height")
)
ENDPOINT = "https://single-runs-api.open-meteo.com/v1/forecast"


def now():
    return datetime.now(UTC)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-ALP-research/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read(4_000_001)
    if not raw or len(raw) > 4_000_000:
        raise ValueError("bad response size")
    return raw


def cycle(raw, acquired):
    value = json.loads(raw).get("last_run_initialisation_time")
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("missing cycle")
    t = datetime.fromtimestamp(value, UTC)
    if t.minute or t.second or not timedelta(0) <= acquired - t <= timedelta(hours=36):
        raise ValueError("stale or invalid cycle")
    return t


def cold_windows(times, values, threshold):
    """UTC hourly samples. Gaps, missing values and warm hours split runs."""
    runs = []
    previous = None
    length = 0
    for t, value in zip(times, values, strict=True):
        if value is None or not math.isfinite(value) or value > threshold:
            length = 0
        else:
            if previous is None or t - previous != timedelta(hours=1):
                length = 0
            length += 1
            if length == 4:
                runs.append({"start_utc": (t - timedelta(hours=3)).isoformat(), "hours": length})
            elif length > 4:
                runs[-1]["hours"] = length
        previous = t
    return runs


def vertical_status(points, z, surface, result):
    """Classify observed interpolation outcome; never extrapolate or change QC."""
    if result is not None:
        return "KNOWN" if finite(result.get("tw_c")) else "INVALID_TW"
    if finite(surface) and z < surface:
        return "BELOW_MODEL_SURFACE"
    if not points:
        return "NO_USABLE_COLUMN"
    for a, b in zip(points, points[1:]):
        if a[0] < z < b[0] and b[0] - a[0] > MAX_GAP:
            return "EXCESSIVE_BRACKET_GAP"
    return "NO_BRACKET"


def error_evidence(exc):
    out = {"status": "UNKNOWN", "error_type": type(exc).__name__}
    if isinstance(exc, urllib.error.HTTPError):
        out["http_status"] = exc.code
    return out


def coverage(raw, model, acquired):
    row = json.loads(raw)
    if not isinstance(row, dict) or row.get("error") or row.get("utc_offset_seconds") != 0:
        raise ValueError("invalid response")
    h = row["hourly"]
    labels = h["time"]
    times = []
    for label in labels:
        t = datetime.fromisoformat(label)
        if t.tzinfo is not None and t.utcoffset() != timedelta(0):
            raise ValueError("non-UTC time")
        times.append(t.replace(tzinfo=UTC))
    if not times or len(times) != len(set(times)) or times != sorted(times):
        raise ValueError("invalid times")
    indexes = [i for i, t in enumerate(times) if t > acquired]
    columns = [column(row, model, i) for i in indexes]
    levels = {str(p): sum(any(pt[4] == str(p) for pt in col) for col in columns) for p in LEVELS}
    counts = {}
    cold = {}
    future = [times[i] for i in indexes]
    rejection_counts = {}
    surface = row.get("elevation")
    for z in range(1600, 2551, 50):
        interpolated = [interpolate(col, z) for col in columns]
        tw = [(value or {}).get("tw_c") for value in interpolated]
        reasons = Counter(vertical_status(col, z, surface, value)
                          for col, value in zip(columns, interpolated, strict=True))
        rejection_counts[str(z)] = dict(sorted(reasons.items()))
        counts[str(z)] = reasons.get("KNOWN", 0)
        if counts[str(z)]:
            cold[str(z)] = {str(k): cold_windows(future, tw, k) for k in (-2, -4)}
    return {"tw_windows_min_4h": cold, "acquired_utc": acquired.isoformat(),
            "vertical_qc": {"schema": "alp-probe-vertical-qc/1",
                            "max_gap_m": MAX_GAP,
                            "outcomes_by_altitude_m": rejection_counts,
                            "field_evidence": vertical_evidence(row, model, indexes),
                            "hourly_column_geometry": [
                                {"valid_at_utc": time.isoformat(),
                                 "levels": [{"height_m": pt[0], "pressure_hpa": pt[3],
                                             "level": pt[4]} for pt in col]}
                                for time, col in zip(future, columns, strict=True)]},
            "usable_hours_by_pressure_hpa": levels, "future_hours": len(indexes), "known_hours_by_altitude_m": counts,
            "returned_lat": row.get("latitude"), "returned_lon": row.get("longitude"),
            "model_surface_m": row.get("elevation"),
            "response_sha256": hashlib.sha256(raw).hexdigest()}


def main():
    out = {"schema": "alp-single-run-probe/2", "status": "EXPERIMENTAL", "models": {},
           "notice": "Explicit requested run, not provider-attested. No skill or operational claim."}
    output = Path("alp-probe-evidence")
    output.mkdir(exist_ok=True)
    for model in MODELS:
        result = {"status": "UNKNOWN", "points": {}}
        out["models"][model] = result
        try:
            components = PROBE_COMPONENTS[model]
            if len(components) != 1:
                raise ValueError("mixed model")
            before = get(META_DET_URL.format(components[0]))
            acquired = now()
            (output / f"{model}-metadata-before.json").write_bytes(before)
            run = cycle(before, acquired)
            result.update(cycle_requested=run.isoformat(), metadata_sha256=hashlib.sha256(before).hexdigest())
            for point, (lat, lon) in POINTS.items():
                q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "elevation": "nan",
                    "cell_selection": "nearest", "models": model, "run": run.strftime("%Y-%m-%dT%H:%M"),
                    "hourly": ",".join(FIELDS), "timezone": "UTC", "forecast_days": 3})
                try:
                    raw = get(ENDPOINT + "?" + q)
                    (output / f"{model}-{point}.json").write_bytes(raw)
                    result["points"][point] = coverage(raw, model, now())
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    result["points"][point] = error_evidence(exc)
            after = get(META_DET_URL.format(components[0]))
            (output / f"{model}-metadata-after.json").write_bytes(after)
            result["cycle_after"] = cycle(after, now()).isoformat()
            result["status"] = ("CYCLE_CHANGED_UNKNOWN" if result["cycle_after"] != run.isoformat()
                                else "CAPTURED_UNATTESTED" if any(
                                    any(p.get("usable_hours_by_pressure_hpa", {}).values()) and any(p.get("known_hours_by_altitude_m", {}).values()) for p in result["points"].values()
                                ) else "UNKNOWN_NO_VERTICAL_COVERAGE")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result.update(error_evidence(exc))
    (output / "receipt.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
