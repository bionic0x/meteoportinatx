#!/usr/bin/env python3
"""Ax E3 shadow diagnostic: hourly native-profile Tw, no calibrated probability."""
from __future__ import annotations

import argparse
import json
import math
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

import geo05_microclima as gm

HOURS = 240
THRESHOLDS = (-2, -4, -6)
UTC = timezone.utc


def finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def axis(start):
    return [(start + timedelta(hours=i)).isoformat() for i in range(HOURS)]


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)).isoformat()


def normalize(row, times):
    """Align by UTC time; missing or invalid fields remain None, never shifted."""
    if not isinstance(row, dict):
        return None
    h = row.get("hourly") or {}
    try:
        stamps = [timestamp(t) for t in h.get("time", [])]
    except (ValueError, TypeError, AttributeError):
        return None
    if not stamps or len(set(stamps)) != len(stamps):
        return None
    index = {t: i for i, t in enumerate(stamps)}
    fields = ["temperature_2m", "dew_point_2m", "wind_speed_10m",
              "wind_direction_10m", "precipitation"] + [
                  f"{v}_{p}hPa" for p in gm.NIVELES
                  for v in ("temperature", "relative_humidity", "geopotential_height")]
    aligned = {"time": times}
    for key in fields:
        values = h.get(key)
        if not isinstance(values, list) or len(values) != len(stamps):
            values = [None] * len(stamps)
        aligned[key] = [values[index[t]] if t in index and finite(values[index[t]]) else None
                        for t in times]
    # Humidity outside the physical range cannot support a profile.
    for p in gm.NIVELES:
        key = f"relative_humidity_{p}hPa"
        aligned[key] = [v if v is not None and 0 < v <= 100 else None for v in aligned[key]]
    elevation = row.get("elevation")
    if not finite(elevation):
        return None
    return {"elevation": elevation, "hourly": aligned}


def night_windows(times, values, threshold):
    """Fixed 17–09 UTC night. Event known only with full coverage or confirmed run."""
    if len(times) != len(values):
        raise ValueError("Time/value length mismatch")
    dates = [datetime.fromisoformat(t) for t in times]
    if any(b - a != timedelta(hours=1) for a, b in zip(dates, dates[1:])):
        raise ValueError("Non-contiguous hourly axis")
    nights = {}
    for stamp, value in zip(times, values):
        dt = datetime.fromisoformat(stamp)
        if 9 <= dt.hour < 17:
            continue
        key = (dt.date() if dt.hour >= 17 else (dt - timedelta(days=1)).date()).isoformat()
        nights.setdefault(key, []).append(value)
    out = {}
    for key, vals in nights.items():
        run = longest = 0
        for v in vals:
            run = run + 1 if finite(v) and v <= threshold else 0
            longest = max(longest, run)
        valid = sum(finite(v) for v in vals)
        event = True if longest >= 4 else (False if len(vals) == valid == 16 else None)
        out[key] = {"event": event, "valid_hours": valid, "longest_confirmed_hours": longest}
    return out


def diagnose(assets, by_model, times):
    result = []
    for a in assets:
        series, flags, meteo = {}, {}, {}
        for model, locations in by_model.items():
            loc = locations[a["_celda"]] if locations is not None else None
            if loc is None:
                continue
            # A missing surface temperature or dew point invalidates that hour.
            # Without a surface anchor the original profile could silently copy an upper level.
            _, values = gm.series_activo(a, loc, 0.0)
            h = loc["hourly"]
            surface_ok = [finite(t) and finite(td) and td <= t
                          for t, td in zip(h["temperature_2m"], h["dew_point_2m"])]
            # Do not treat copied model surface values below ground as local evidence.
            series[model] = [v[0] if ok and finite(v[0]) and "bajo_superficie_modelo" not in v[2]
                             else None for v, ok in zip(values, surface_ok)]
            flags[model] = sum("bajo_superficie_modelo" in v[2] for v in values)
            # Keep paired fields from the same model; do not combine marginal medians.
            meteo[model] = {
                "t_c": [v[3] if series[model][i] is not None and finite(v[3]) else None
                        for i, v in enumerate(values)],
                "wind_ms": [x if finite(x) and x >= 0 else None for x in h["wind_speed_10m"]],
                "precip_mm": [v[4] if finite(v[4]) and v[4] >= 0 else None for v in values],
            }
        daily = {}
        for threshold in THRESHOLDS:
            events = {m: night_windows(times, v, threshold) for m, v in series.items()}
            for night in sorted({k for d in events.values() for k in d}):
                votes = {m: d[night] for m, d in events.items() if night in d}
                known = [r["event"] for r in votes.values() if r["event"] is not None]
                daily.setdefault(night, {})[str(threshold)] = {
                    "deterministic_agreement": sum(known) / len(known) if known else None,
                    "n_valid_models": len(known), "models": votes}
        central = []
        for i in range(len(times)):
            vals = [v[i] for v in series.values() if v[i] is not None]
            central.append(round(statistics.median(vals), 2) if vals else None)
        result.append({"id": a["id"], "lat": a["lat"], "lon": a["lon"], "z": a["z"],
                       "sector": "UNKNOWN", "tw_median_c": central, "tw_by_model_c": series,
                       "below_surface_excluded_hours": flags, "nights": daily,
                       "meteo_by_model": meteo, "rad21dic": a.get("rad21dic")})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relief-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    assets = gm.leer_activos(args.relief_dir)
    if len(assets) != 141 or any(a["estacion"] != "ax-3-domaines" for a in assets):
        raise ValueError("Expected 141 Ax assets")
    groups = gm.celdas(assets)
    coords = []
    for i, key in enumerate(sorted(groups)):
        group = groups[key]
        for a in group:
            a["_celda"] = i
        coords.append((statistics.mean(a["lat"] for a in group),
                       statistics.mean(a["lon"] for a in group)))
    now = datetime.now(UTC)
    times = axis(now.replace(minute=0, second=0, microsecond=0))
    raw = {}
    for model in gm.MODELOS:
        if args.synthetic:
            h = {"time": times, "temperature_2m": [-5.] * HOURS, "dew_point_2m": [-7.] * HOURS,
                 "wind_speed_10m": [2.] * HOURS, "wind_direction_10m": [0.] * HOURS,
                 "precipitation": [0.] * HOURS}
            for p, z in zip(gm.NIVELES, (1600., 2000., 2500., 3000.)):
                h[f"geopotential_height_{p}hPa"] = [z] * HOURS
                h[f"temperature_{p}hPa"] = [-6.] * HOURS
                h[f"relative_humidity_{p}hPa"] = [80.] * HOURS
            rows = [{"elevation": 1300., "hourly": h} for _ in coords]
        else:
            rows = gm.fetch_perfiles(coords, model, horas=HOURS)
        raw[model] = [normalize(r, times) for r in rows] if rows and len(rows) == len(coords) else None
    results = diagnose(assets, raw, times)
    valid = sum(any(v is not None for v in a["tw_median_c"]) for a in results)
    coverage = {m: sum(sum(v is not None for v in a["tw_by_model_c"].get(m, []))
                       for a in results) for m in gm.MODELOS}
    if args.synthetic and valid != 141:
        raise ValueError("Synthetic coverage failure")
    report = {"issued_utc": now.isoformat(), "kind": "SYNTHETIC" if args.synthetic else "SHADOW",
              "times": times, "assets": results, "assets_with_tw": valid,
              "profile_cells": len(coords), "model_cycle": "UNVERIFIED",
              "valid_asset_hours_by_model": coverage,
              "warnings": ["Deterministic agreement is not ensemble probability",
                           "No calibrated microclimate correction or verified sector polygons",
                           "Paired wind is unadjusted model 10m wind, not measured cannon wind",
                           "No production, opening, or operational forecast inference"]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("kind", "assets_with_tw", "profile_cells", "model_cycle", "valid_asset_hours_by_model")}))
    if not valid:
        raise ValueError("No usable profile coverage")


if __name__ == "__main__":
    main()
