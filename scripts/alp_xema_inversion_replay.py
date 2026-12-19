#!/usr/bin/env python3
"""Replay immutable XEMA autumn evidence: exact-time inversion pairs, no recapture."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import statistics
import zipfile

ARTIFACT_ID = 17306563302
ARTIFACT_SIZE = 202170
ARTIFACT_SHA256 = "8583b442e771b9cc8861f8b8cdb42564fd785538159d605c8ebe8034868c87af"
PERIODS = {
    "nov08": ("2026-11-08T00:00:00", "2026-11-15T00:00:00"),
    "nov15": ("2026-11-15T00:00:00", "2026-11-22T00:00:00"),
    "nov22": ("2026-11-22T00:00:00", "2026-11-29T00:00:00"),
    "nov29": ("2026-11-29T00:00:00", "2026-12-06T00:00:00"),
    "dec06": ("2026-12-06T00:00:00", "2026-12-11T00:00:00"),
}
CODES = ("32", "33", "34")
STEP = dt.timedelta(minutes=30)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stamp(value):
    t = dt.datetime.fromisoformat(value)
    if t.tzinfo is not None:
        t = t.astimezone(dt.timezone.utc).replace(tzinfo=None)
    if t.minute not in (0, 30) or t.second or t.microsecond:
        raise ValueError("unexpected XEMA half-hour timestamp")
    return t


def index_rows(rows, station, start, end):
    grouped = collections.defaultdict(list)
    if not isinstance(rows, list) or len(rows) >= 5000:
        raise ValueError("invalid or truncated capture")
    for row in rows:
        code = str(row.get("codi_variable", ""))
        if row.get("codi_estacio") != station or code not in CODES:
            raise ValueError("wrong station or field")
        if row.get("codi_base") != "SH":
            continue
        t = stamp(row["data_lectura"])
        if not start <= t < end:
            raise ValueError("timestamp outside frozen query")
        grouped[t, code].append(row)
    result = {}
    excluded = collections.Counter()
    limits = {"32": (-100, 60), "33": (0, 100), "34": (200, 1100)}
    for (t, code), records in grouped.items():
        if len(records) != 1:
            excluded[f"{code}/duplicate"] += 1
            continue
        if records[0].get("codi_estat") != "V":
            excluded[f"{code}/not_validated"] += 1
            continue
        try:
            v = float(records[0]["valor_lectura"])
        except (ValueError, TypeError, KeyError):
            excluded[f"{code}/invalid_value"] += 1
            continue
        lo, hi = limits[code]
        if not math.isfinite(v) or not (lo < v <= hi if code == "33" else lo < v < hi):
            excluded[f"{code}/invalid_value"] += 1
            continue
        result.setdefault(t, {})[code] = v
    return result, dict(sorted(excluded.items()))


def episodes(pairs, threshold):
    runs = []
    current = []
    for t, delta in pairs:
        if delta > threshold:
            if current and t - current[-1][0] != STEP:
                runs.append(current)
                current = []
            current.append((t, delta))
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return [{"first_utc": r[0][0].isoformat(), "last_utc": r[-1][0].isoformat(),
             "samples": len(r), "max_delta_c": round(max(v for _, v in r), 3)}
            for r in runs]


def characterize(pairs, start=None, end=None):
    """Describe support, UTC hour-of-day and sampled episodes, not continuous duration."""
    if (start is None) != (end is None):
        raise ValueError("both capture boundaries required")
    if start is not None and (end <= start or (end-start) % STEP
                              or any(not start <= t < end for t, _ in pairs)):
        raise ValueError("invalid capture boundaries")
    expected = collections.Counter()
    if start is not None:
        t = start
        while t < end:
            expected[t.hour] += 1
            t += STEP
    bins = {hour: [] for hour in range(24)}
    for t, delta in pairs:
        bins[t.hour].append(delta)
    hourly = []
    for hour, vals in bins.items():
        n = len(vals)
        hourly.append({
            "hour_utc": hour, "valid_pairs": n,
            "expected_pairs": expected[hour] if start is not None else None,
            "coverage_pct": round(100*n/expected[hour], 3) if expected[hour] else None,
            "median_delta_c": round(statistics.median(vals), 3) if n else None,
            "thresholds": {str(k): {"positive_pairs": sum(v > k for v in vals),
                                   "fraction": round(sum(v > k for v in vals)/n, 6) if n else None}
                           for k in (0, 1, 2)},
        })
    times = {t for t, _ in pairs}
    thresholds = {}
    for k in (0, 1, 2):
        runs = episodes(pairs, k)
        for event in runs:
            first, last = stamp(event["first_utc"]), stamp(event["last_utc"])
            event["observed_span_minutes"] = int((last-first).total_seconds()/60)
            event["left_censored"] = first-STEP not in times
            event["right_censored"] = last+STEP not in times
        positive = [v for _, v in pairs if v > k]
        spans = [r["observed_span_minutes"] for r in runs]
        thresholds[str(k)] = {
            "episode_count": len(runs),
            "positive_pairs": len(positive),
            "median_positive_delta_c": round(statistics.median(positive), 3) if positive else None,
            "max_delta_c": round(max(positive), 3) if positive else None,
            "median_observed_span_minutes": statistics.median(spans) if spans else None,
            "max_observed_span_minutes": max(spans) if spans else None,
            "censored_episode_count": sum(r["left_censored"] or r["right_censored"] for r in runs),
            "episodes": runs,
        }
    total = sum(expected.values()) if start is not None else None
    return {"clock": "UTC", "expected_pairs": total, "valid_pairs": len(pairs),
            "missing_pairs": total-len(pairs) if total is not None else None,
            "coverage_pct": round(100*len(pairs)/total, 3) if total else None,
            "hourly": hourly, "thresholds": thresholds,
            "scope": "Observed pair support; gaps split episodes; spans between samples are not continuous duration."}


def contrast(low, high, start=None, end=None):
    lo = {t for t, v in low.items() if "32" in v}
    hi = {t for t, v in high.items() if "32" in v}
    common = sorted(lo & hi)
    pairs = [(t, high[t]["32"] - low[t]["32"]) for t in common]
    complete = sum(all(code in low[t] and code in high[t] for code in CODES) for t in common)
    return {"state": "COMPLETE_PAIRS_PRESENT" if pairs else "UNKNOWN",
            "valid_temperature_low": len(lo), "valid_temperature_high": len(hi),
            "common_temperature_pairs": len(common),
            "only_low": len(lo - hi), "only_high": len(hi - lo),
            "common_valid_triples_both_stations": complete,
            "characterization": characterize(pairs, start, end),
            "median_delta_c": round(statistics.median(v for _, v in pairs), 3) if pairs else None,
            "thresholds": {str(k): {"positive_pairs": sum(v > k for _, v in pairs),
                                    "episodes": episodes(pairs, k)} for k in (0, 1, 2)}}


def read_member(z, name, expected=None):
    if Path(name).name != name or name not in z.namelist():
        raise ValueError("invalid archive member")
    info = z.getinfo(name)
    if info.file_size > 3_000_000:
        raise ValueError("oversized member")
    raw = z.read(info)
    if expected is not None and digest(raw) != expected:
        raise ValueError("inner SHA-256 mismatch")
    return json.loads(raw)


def replay(path):
    raw = path.read_bytes()
    if len(raw) != ARTIFACT_SIZE or digest(raw) != ARTIFACT_SHA256:
        raise ValueError("original artifact size or SHA-256 mismatch")
    full = {"YN": {}, "VS": {}}
    windows = {}
    with zipfile.ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())) or z.testzip() is not None:
            raise ValueError("duplicate or corrupt ZIP member")
        receipt = read_member(z, "receipt.json")
        metadata = read_member(z, "variables.json", receipt["metadata_sha256"])
        expected = {"32": ("Temperatura", "°C"), "33": ("Humitat relativa", "%"),
                    "34": ("Pressió atmosfèrica", "hPa")}
        actual = {str(r["codi_variable"]): (r["nom_variable"], r["unitat"]) for r in metadata}
        if any(actual.get(k) != v for k, v in expected.items()):
            raise ValueError("unexpected variable metadata")
        for period, (start, end) in PERIODS.items():
            current = {}
            excluded = {}
            for sid in ("YN", "VS"):
                rec = receipt["results"][f"{sid}/{period}"]
                name = f"{sid}-{period}.json"
                if (rec["start_utc"], rec["end_utc_exclusive"], rec["raw_file"]) != (start, end, name):
                    raise ValueError("unexpected capture window")
                rows = read_member(z, name, rec["raw_sha256"])
                values, rejected = index_rows(rows, sid, stamp(start), stamp(end))
                if full[sid].keys() & values.keys():
                    raise ValueError("overlapping capture windows")
                full[sid].update(values)
                current[sid] = values
                excluded[sid] = rejected
            windows[period] = {**contrast(current["YN"], current["VS"], stamp(start), stamp(end)), "exclusions": excluded}
    return {"schema": "alp-xema-inversion-replay/1", "artifact_id": ARTIFACT_ID,
            "artifact_sha256": ARTIFACT_SHA256, "pair": ["YN", "VS"],
            "delta_definition": "T_Lac_Redon - T_Vielha; positive is inversion between observed endpoints",
            "scope": "exact validated half-hour pairs; gaps split episodes; sample counts are not continuous duration",
            "pressure_reference": "UNCONFIRMED; no pressure or wet-bulb inference",
            "windows": windows, "aggregate": contrast(full["YN"], full["VS"], stamp(PERIODS["nov08"][0]), stamp(PERIODS["dec06"][1]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = replay(args.source)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    compact = result["aggregate"].copy()
    compact["thresholds"] = {k: {"positive_pairs": v["positive_pairs"], "episode_count": len(v["episodes"])}
                             for k, v in compact["thresholds"].items()}
    for v in compact["characterization"]["thresholds"].values():
        v.pop("episodes")
    print(json.dumps(compact, allow_nan=False))


if __name__ == "__main__":
    main()
