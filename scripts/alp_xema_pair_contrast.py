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


def compare(low, high):
    common = sorted(low.keys() & high.keys())
    dz_km = (STATIONS["VS"] - STATIONS["YN"]) / 1000
    return [(t, (high[t][0] - low[t][0]) / dz_km, high[t][0] - low[t][0],
             low[t][2] - high[t][2]) for t in common]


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
            "median_raw_pressure_difference_hpa": statistics.median(r[3] for r in rows) if n else None}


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
