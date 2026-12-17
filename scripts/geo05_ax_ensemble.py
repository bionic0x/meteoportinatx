#!/usr/bin/env python3
"""Independent Ax shadow ensemble baseline, not a native-profile downscaling."""
from __future__ import annotations

import argparse
import json
import statistics
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import geo05_ax_microclima as ax
import geo05_microclima as gm
import pirineo_meta as pm

MIN_MEMBERS = 10
BAND_M = 100


def group_assets(assets):
    groups = {}
    for a in assets:
        if not ax.finite(a["z"]):
            raise ValueError("Missing DEM elevation")
        key = (round(a["lat"] / gm.CELDA), round(a["lon"] / gm.CELDA),
               int(a["z"] // BAND_M))
        groups.setdefault(key, []).append(a)
    return [{"id": ":".join(map(str, k)), "lat": statistics.mean(a["lat"] for a in rows),
             "lon": statistics.mean(a["lon"] for a in rows),
             "elevation": statistics.mean(a["z"] for a in rows),
             "assets": sorted(a["id"] for a in rows),
             "max_elevation_difference_m": max(abs(a["z"] - statistics.mean(b["z"] for b in rows))
                                               for a in rows)}
            for k, rows in sorted(groups.items())]


def url(model, points):
    q = {"latitude": ",".join(str(p["lat"]) for p in points),
         "longitude": ",".join(str(p["lon"]) for p in points),
         "elevation": ",".join(str(p["elevation"]) for p in points),
         "models": model, "hourly": ("temperature_2m,dew_point_2m,relative_humidity_2m"
                                      if model == "dwd_icon_eu_eps" else "temperature_2m,dew_point_2m"),
         "forecast_days": 11, "timezone": "UTC"}
    return "https://ensemble-api.open-meteo.com/v1/ensemble?" + urllib.parse.urlencode(q)


def member_dew(t, td, rh):
    """Prefer native dew point. Use valid same-member RH only when Td is missing."""
    if not ax.finite(t):
        return None, "UNKNOWN"
    if ax.finite(td):
        return (td, "native") if td <= t else (None, "UNKNOWN")
    if ax.finite(rh) and 0 < rh <= 100:
        return gm.td_desde_hr(t, rh), "derived_RH"
    return None, "UNKNOWN"


def summarize(row, model, point, times):
    h = row.get("hourly") or {}
    stamps = [ax.timestamp(t) for t in h.get("time", [])]
    if not stamps or len(stamps) != len(set(stamps)):
        raise ValueError("Invalid source time axis")
    index = {t: i for i, t in enumerate(stamps)}
    temp = pm._members(h, "temperature_2m", model)
    dew = pm._members(h, "dew_point_2m", model)
    rh = pm._members(h, "relative_humidity_2m", model)
    members = sorted(set(temp) | set(dew) | set(rh))
    votes = {}
    pressure = gm.pressure_hpa_at(point["elevation"])
    for m in members:
        tv, dv = temp.get(m, []), dew.get(m, [])
        if len(tv) != len(stamps):
            tv = [None] * len(stamps)
        if len(dv) != len(stamps):
            dv = [None] * len(stamps)
        rv = rh.get(m, [])
        if len(rv) != len(stamps):
            rv = [None] * len(stamps)
        tw = []
        for t in times:
            i = index.get(t)
            v, d, r = (tv[i], dv[i], rv[i]) if i is not None else (None, None, None)
            d, _ = member_dew(v, d, r)
            tw.append(gm.wet_bulb_psychro(v, d, pressure)
                      if ax.finite(v) and ax.finite(d) and d <= v else None)
        for threshold in ax.THRESHOLDS:
            for night, event in ax.night_windows(times, tw, threshold).items():
                votes.setdefault(night, {}).setdefault(str(threshold), []).append(event["event"])
    return {night: {k: {"fraction": sum(v is True for v in vals) / len(vals)
                                if len(vals) >= MIN_MEMBERS and None not in vals else None,
                        "fraction_lower": sum(v is True for v in vals) / len(vals)
                                if len(vals) >= MIN_MEMBERS else None,
                        "fraction_upper": sum(v is not False for v in vals) / len(vals)
                                if len(vals) >= MIN_MEMBERS else None,
                        "n_members": len(vals), "n_unknown": vals.count(None)}
                    for k, vals in thresholds.items()} for night, thresholds in votes.items()}


def source_diagnostics(row, model, times):
    """Report source fields and paired coverage without interpolating missing hours."""
    h = row.get("hourly") or {}
    stamps = [ax.timestamp(t) for t in h.get("time", [])]
    index = {t: i for i, t in enumerate(stamps)}
    fields = {v: pm._members(h, v, model) for v in ("temperature_2m", "dew_point_2m", "relative_humidity_2m")}
    ids = set().union(*(set(d) for d in fields.values()))
    counts = {}
    for key, series in fields.items():
        counts[key] = {"members": len(series),
                       "finite_samples": sum(ax.finite(v) for vals in series.values() for v in vals),
                       "members_with_values": sum(any(ax.finite(v) for v in vals) for vals in series.values())}
    paired = 0
    native = derived = 0
    by_hour = []
    for t in times:
        i = index.get(t)
        count = 0
        if i is not None:
            for m in ids:
                a = fields["temperature_2m"].get(m, [])
                b = fields["dew_point_2m"].get(m, [])
                r = fields["relative_humidity_2m"].get(m, [])
                d, origin = member_dew(a[i] if i < len(a) else None,
                                       b[i] if i < len(b) else None,
                                       r[i] if i < len(r) else None)
                if d is not None:
                    count += 1
                    native += origin == "native"
                    derived += origin == "derived_RH"
        paired += count
        by_hour.append(count)
    return {"source_hours": len(stamps), "source_start": min(stamps, default=None),
            "source_end": max(stamps, default=None), "fields": counts,
            "paired_member_hours": paired, "native_td_member_hours": native,
            "derived_rh_member_hours": derived, "paired_members_by_hour": by_hour,
            "requested_hour_count": len(times), "hourly_keys_sample": sorted(h)[:12]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--relief-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    assets = gm.leer_activos(args.relief_dir)
    if len(assets) != 141 or len({a["id"] for a in assets}) != 141:
        raise ValueError("Unexpected inventory")
    points = group_assets(assets)
    now = datetime.now(timezone.utc)
    times = ax.axis(now.replace(minute=0, second=0, microsecond=0))
    models, errors, diagnostics = {}, {}, {}
    for model, family in pm.ENSEMBLES.items():
        try:
            rows = pm._get_json(url(model, points))
            rows = rows if isinstance(rows, list) else [rows]
            if len(rows) != len(points):
                raise ValueError("Location count mismatch")
            diagnostics[family] = {p["id"]: source_diagnostics(r, model, times)
                                   for p, r in zip(points, rows)}
            models[family] = {p["id"]: summarize(r, model, p, times)
                              for p, r in zip(points, rows)}
        except Exception as exc:
            errors[model] = str(exc)
    report = {"kind": "SHADOW", "issued_utc": now.isoformat(), "cycle": "UNVERIFIED",
              "method": "Provider elevation-adjusted 2m baseline, 100m bands; not native vertical profiles",
              "points": points, "families": models, "errors": errors,
              "source_diagnostics": diagnostics,
              "warnings": ["Uncalibrated member fractions, not probabilities",
                           "Partial members retained as bounds, not negative votes",
                           "DWD Td may be derived from same-member T/RH; source counts reported",
                           "No production estimates or independent per-cannon ensemble"]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
    coverage = {family: {"groups": len(groups),
                         "known_member_events": sum(r["n_members"] - r["n_unknown"]
                                                    for p in groups.values() for n in p.values() for r in n.values()),
                         "unknown_member_events": sum(r["n_unknown"] for p in groups.values()
                                                      for n in p.values() for r in n.values())}
                for family, groups in models.items()}
    print(json.dumps({"groups": len(points), "families_returned": list(models),
                      "coverage": coverage, "errors": errors,
                      "source_diagnostics_first_group": {f: next(iter(g.values()), {}) for f, g in diagnostics.items()}}))
    if not any(row["n_members"] >= MIN_MEMBERS and row["n_unknown"] < row["n_members"]
               for family in models.values() for point in family.values()
               for night in point.values() for row in night.values()):
        raise ValueError("No ensemble member evidence")


if __name__ == "__main__":
    main()
