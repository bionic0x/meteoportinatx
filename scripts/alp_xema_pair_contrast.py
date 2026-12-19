#!/usr/bin/env python3
"""Frozen XEMA station-pair temperature contrast; no NWP skill or pressure calibration."""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import zipfile

PIN = "8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af"
CODES = ("32", "33", "34")
STATIONS = {"YN": 1029, "VS": 2245}
MAX_BYTES = 16 * 1024 * 1024


def digest(raw):
    return sha256(raw).hexdigest()


def triples(rows, station, start, end):
    if not isinstance(rows, list) or len(rows) >= 5000 or end <= start:
        raise ValueError("invalid or truncated capture")
    groups = defaultdict(list)
    for row in rows:
        code = str(row.get("codi_variable"))
        if row.get("codi_estacio") != station or code not in CODES:
            raise ValueError("station or variable mismatch")
        t = datetime.fromisoformat(row["data_lectura"])
        if t.tzinfo is not None or not start <= t < end or t.minute not in (0, 30) or t.second or t.microsecond:
            raise ValueError("unexpected source timestamp")
        if row.get("codi_base") == "SH":
            groups[t, code].append(row)
    result = {}
    for ts in sorted({k[0] for k in groups}):
        records = [groups[ts, c] for c in CODES]
        if not all(len(a) == 1 and a[0].get("codi_estat") == "V" for a in records):
            continue
        try:
            t, rh, p = (float(a[0]["valor_lectura"]) for a in records)
        except (ValueError, KeyError, TypeError):
            continue
        if all(map(math.isfinite, (t, rh, p))) and -100 < t < 60 and 0 < rh <= 100 and 200 < p < 1100:
            result[ts] = (t, rh, p)
    return result


RD, G, EPSILON = 287.05, 9.80665, 0.622
FIXED_LAPSE_C_KM = -6.5


def virtual_temperature(observation):
    """Diagnostic under the unverified hypothesis that raw pressure is local."""
    t, rh, p = observation
    # Magnus water saturation approximation; not an instrument calibration.
    e = rh / 100 * 6.112 * math.exp(17.67 * t / (t + 243.5))
    if not 0 <= e < p:
        return None
    return (t + 273.15) / (1 - (1 - EPSILON) * e / p)


def pressure_closure(low, high, dz_m):
    """Endpoint-mean Tv approximation across distinct sites, not a sounding."""
    a, b = virtual_temperature(low), virtual_temperature(high)
    if a is None or b is None:
        return None, None
    tv = (a + b) / 2
    implied_dz = RD * tv / G * math.log(low[2] / high[2])
    estimated_high = low[2] * math.exp(-G * dz_m / (RD * tv))
    return implied_dz, estimated_high - high[2]


def compare(low, high):
    common = sorted(low.keys() & high.keys())
    dz_m = STATIONS["VS"] - STATIONS["YN"]
    dz_km = dz_m / 1000
    rows = []
    for t in common:
        a, b = low[t], high[t]
        delta = b[0] - a[0]
        implied, pressure_error = pressure_closure(a, b, dz_m)
        temp_error = a[0] + FIXED_LAPSE_C_KM * dz_km - b[0]
        rows.append((t, delta / dz_km, delta, a[2] - b[2],
                     implied, pressure_error, temp_error))
    return rows


def fixed_lapse_error(rows):
    errors = [r[6] for r in rows]
    return {"n": len(errors),
            "bias_c": statistics.mean(errors) if errors else None,
            "mae_c": statistics.mean(abs(v) for v in errors) if errors else None,
            "rmse_c": math.sqrt(statistics.mean(v*v for v in errors)) if errors else None}


def pressure_summary(rows):
    valid = [r for r in rows if r[4] is not None and r[5] is not None]
    heights = [r[4] for r in valid]
    errors = [r[5] for r in valid]
    return {"n": len(valid), "unavailable": len(rows) - len(valid),
            "median_implied_separation_m": statistics.median(heights) if heights else None,
            "min_implied_separation_m": min(heights) if heights else None,
            "max_implied_separation_m": max(heights) if heights else None,
            "median_residual_hpa": statistics.median(errors) if errors else None,
            "mae_residual_hpa": statistics.mean(abs(v) for v in errors) if errors else None}


def summary(rows, expected):
    if len(rows) > expected:
        raise ValueError("paired denominator mismatch")
    n = len(rows)
    return {"expected_half_hours": expected, "paired_half_hours": n,
            "upper_warmer_count": sum(r[2] > 0 for r in rows),
            "upper_warmer_fraction": sum(r[2] > 0 for r in rows) / n if n else None,
            "median_pair_gradient_c_km": statistics.median(r[1] for r in rows) if n else None,
            "min_pair_gradient_c_km": min(r[1] for r in rows) if n else None,
            "max_pair_gradient_c_km": max(r[1] for r in rows) if n else None,
            "median_raw_pressure_difference_hpa": statistics.median(r[3] for r in rows) if n else None,
            "fixed_lapse_c_km": FIXED_LAPSE_C_KM,
            "fixed_lapse_spatial_error": {"all": fixed_lapse_error(rows),
                "upper_warmer": fixed_lapse_error([r for r in rows if r[2] > 0]),
                "upper_not_warmer": fixed_lapse_error([r for r in rows if r[2] <= 0])},
            "local_pressure_hypothesis_closure": pressure_summary(rows)}


def audit(path):
    if path.stat().st_size > MAX_BYTES or digest(path.read_bytes()) != PIN:
        raise ValueError("frozen ZIP mismatch")
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES or z.testzip() is not None:
            raise ValueError("archive size or CRC mismatch")
        receipt = json.loads(z.read("receipt.json"))
        meta = z.read("variables.json")
        if digest(meta) != receipt["metadata_sha256"]:
            raise ValueError("metadata digest mismatch")
        md = {str(r["codi_variable"]): (r["nom_variable"], r["unitat"]) for r in json.loads(meta)}
        if [md[c] for c in CODES] != [("Temperatura", "°C"), ("Humitat relativa", "%"), ("Pressió atmosfèrica", "hPa")]:
            raise ValueError("variable metadata mismatch")
        periods, counts = {}, 0
        for key, row in receipt["results"].items():
            station, period = key.split("/")
            if row["raw_file"] != f"{station}-{period}.json":
                raise ValueError("unexpected raw member")
            raw = z.read(row["raw_file"])
            if digest(raw) != row["raw_sha256"]:
                raise ValueError("raw member digest mismatch")
            start, end = [datetime.fromisoformat(row[k]) for k in ("start_utc", "end_utc_exclusive")]
            values = triples(json.loads(raw), station, start, end)
            if len(values) != row["unique_simultaneous_valid_triples"]:
                raise ValueError("triple count mismatch")
            counts += len(values)
            if station in STATIONS:
                periods.setdefault(period, {})[station] = (start, end, values)
        seen = set()
        all_rows, expected = [], 0
        results = {}
        for period, sides in sorted(periods.items(), key=lambda p: p[1]["YN"][0]):
            a, b = sides["YN"], sides["VS"]
            if a[:2] != b[:2] or (a[1] - a[0]) % timedelta(minutes=30):
                raise ValueError("paired time window mismatch")
            axis = {a[0] + i * timedelta(minutes=30)
                    for i in range((a[1] - a[0]) // timedelta(minutes=30))}
            if seen & axis:
                raise ValueError("overlapping periods")
            seen.update(axis)
            rows = compare(a[2], b[2])
            results[period] = summary(rows, len(axis))
            all_rows.extend(rows)
            expected += len(axis)
    return {"schema": "alp-xema-pair-contrast/1", "source_archive_sha256": PIN,
            "station_elevations_m": STATIONS, "all_station_valid_triples": counts,
            "periods": results, "total": summary(all_rows, expected),
            "pressure_reference_verified": False, "time_basis": "exact common source labels as recorded; no time shift",
            "scope": "descriptive contrast across two different sites; not a vertical sounding or independent forecast verification",
            "pressure_diagnostic_scope": "assume local raw pressure; approximate mean virtual temperature by endpoint average; no verified reference",
            "lapse_diagnostic_scope": "simultaneous upper-station estimate from observed lower-station temperature, not forecast skill; stratification uses observed sign retrospectively",
            "operational_release_ready": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    result = audit(a.archive)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["total"], allow_nan=False))


if __name__ == "__main__":
    main()
