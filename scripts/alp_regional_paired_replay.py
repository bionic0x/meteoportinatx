#!/usr/bin/env python3
"""Paired regional model coverage and Tw disagreement on frozen responses."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import statistics
import zipfile

from alp_microclimate import MAX_GAP, column, finite, interpolate

PIN = "151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f"
MODELS = ("icon_eu", "meteofrance_arome_france")
SITES = ("masella", "la_molina", "font_romeu", "arcalis")
BANDS = tuple(range(1600, 2551, 50))
KEYS = ("both", "icon_only", "arome_only", "neither", "expected", "disagree_minus2", "disagree_minus4")
MAX_BYTES = 16 * 1024 * 1024


def digest(b):
    return sha256(b).hexdigest()


def utc(label):
    t = datetime.fromisoformat(label)
    if t.tzinfo is None:
        return t.replace(tzinfo=timezone.utc)
    if t.utcoffset().total_seconds() != 0:
        raise ValueError("non-UTC time")
    return t


def paired_samples(samples):
    counts = Counter({key: 0 for key in KEYS})
    differences = []
    for a, b in samples:
        counts["expected"] += 1
        if finite(a) and finite(b):
            counts["both"] += 1
            differences.append(b - a)
            for threshold, key in ((-2, "disagree_minus2"), (-4, "disagree_minus4")):
                counts[key] += int((a <= threshold) != (b <= threshold))
        elif finite(a):
            counts["icon_only"] += 1
        elif finite(b):
            counts["arome_only"] += 1
        else:
            counts["neither"] += 1
    return counts, differences


def summary(counts, differences):
    if counts["both"] != len(differences) or sum(counts[k] for k in KEYS[:4]) != counts["expected"]:
        raise ValueError("coverage accounting mismatch")
    return {**counts, "tw_difference_mean_c_arome_minus_icon": statistics.mean(differences) if differences else None,
            "tw_absolute_difference_mean_c": statistics.mean(abs(v) for v in differences) if differences else None}


def load_response(z, rec, model, site):
    p = rec["models"][model]["points"][site]
    raw = z.read(f"{model}-{site}.json")
    if digest(raw) != p["response_sha256"]:
        raise ValueError("raw response digest mismatch")
    row = json.loads(raw)
    if not isinstance(row, dict) or row.get("error") or row.get("utc_offset_seconds") != 0:
        raise ValueError("invalid response")
    times = [utc(t) for t in row["hourly"]["time"]]
    if not times or times != sorted(set(times)) or any(t.minute or t.second or t.microsecond for t in times):
        raise ValueError("non-unique or irregular time labels")
    return row, {t: i for i, t in enumerate(times)}, utc(p["acquired_utc"])


def band_values(row, model, i):
    points = column(row, model, i)
    return [(interpolate(points, z) or {}).get("tw_c") for z in BANDS]


def audit(path):
    if path.stat().st_size > MAX_BYTES or digest(path.read_bytes()) != PIN:
        raise ValueError("frozen ZIP mismatch")
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_BYTES or z.testzip() is not None:
            raise ValueError("invalid archive")
        rec = json.loads(z.read("receipt.json"))
        for model in MODELS:
            m = rec["models"][model]
            if m["status"] != "CAPTURED_UNATTESTED" or m["cycle_requested"] != m["cycle_after"]:
                raise ValueError("unstable or unavailable requested cycle")
        cycles = [rec["models"][m]["cycle_requested"] for m in MODELS]
        if len(set(cycles)) != 1:
            raise ValueError("requested cycle mismatch")
        sites, total, diff = {}, Counter({k: 0 for k in KEYS}), []
        for site in SITES:
            a, b = [load_response(z, rec, m, site) for m in MODELS]
            cutoff = max(a[2], b[2])
            common = sorted(t for t in a[1].keys() & b[1].keys() if t > cutoff)
            samples = []
            for t in common:
                av = band_values(a[0], MODELS[0], a[1][t])
                bv = band_values(b[0], MODELS[1], b[1][t])
                samples.extend(zip(av, bv, strict=True))
            counts, ds = paired_samples(samples)
            sites[site] = {**summary(counts, ds), "common_future_hours": len(common),
                           "returned_grid": {m: {"latitude": d[0]["latitude"], "longitude": d[0]["longitude"],
                                                 "elevation_m": d[0]["elevation"]} for m, d in zip(MODELS, (a, b))}}
            total.update(counts)
            diff.extend(ds)
    return {"schema": "alp-regional-paired-replay/1", "source_archive_sha256": PIN,
            "cycle_requested_utc": cycles[0], "provider_cycle_attested": False,
            "bands_m": BANDS, "max_vertical_gap_m": MAX_GAP, "sites": sites,
            "total": summary(total, diff), "scientific_skill_verified": False,
            "operational_release_ready": False,
            "scope": "same requested cycle and valid time, different returned grids; paired availability and disagreement only"}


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
