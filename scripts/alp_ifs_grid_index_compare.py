#!/usr/bin/env python3
"""Compare pressure metadata at 0.1 and 0.25 degrees, not forecast values."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request
import zipfile

DATE, TIME = "20261218", "0600"
STEPS = (9, 12)
PARAMS = ("t", "r", "q", "z", "gh")
TARGET = (650, 700, 750, 800, 850, 925, 1000)
MAX_INDEX = 2 * 1024 * 1024
BASELINE_SHA = "a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be"
ROOT = "https://data.ecmwf.int/forecasts/20261218/06z/ifs/0p1/oper/"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def summarize(raw, step):
    if not raw or len(raw) > MAX_INDEX:
        raise ValueError("invalid index size")
    levels = {p: set() for p in PARAMS}
    count = 0
    for line in raw.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        count += 1
        if (str(row.get("date")), str(row.get("time")).zfill(4),
            row.get("stream"), row.get("type")) != (DATE, TIME, "oper", "fc"):
            raise ValueError("unexpected cycle or product")
        if row.get("levtype") != "pl" or row.get("param") not in PARAMS:
            continue
        if str(row.get("step")) != str(step):
            raise ValueError("unexpected pressure field lead")
        p = row["param"]
        level = int(row["levelist"])
        if not 1 <= level <= 1100 or level in levels[p]:
            raise ValueError("invalid or duplicate level")
        levels[p].add(level)
    if not count or not levels["t"]:
        raise ValueError("no pressure temperature inventory")
    # Temperature + either humidity representation + either height
    # representation are sufficient candidates; decoding and units remain gates.
    joint = levels["t"] & (levels["r"] | levels["q"]) & (levels["z"] | levels["gh"])
    return {"index_sha256": digest(raw), "index_rows": count,
            "levels_hpa": {p: sorted(v) for p, v in levels.items()},
            "candidate_levels_hpa": sorted(joint),
            "target_availability": {str(n): ("CANDIDATE_IN_INDEX" if n in joint else
                                    "INCOMPLETE_OR_ABSENT") for n in TARGET},
            "field_values_verified": False}


def fetch_index(url):
    req = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-ALP-research/0.1",
                                                "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status != 200 or resp.geturl() != url:
            raise ValueError("unexpected index HTTP response")
        raw = resp.read(MAX_INDEX + 1)
    if not raw or len(raw) > MAX_INDEX:
        raise ValueError("index size outside bound")
    return raw


def baseline(archive):
    if digest(archive.read_bytes()) != BASELINE_SHA:
        raise ValueError("baseline ZIP digest mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("baseline CRC mismatch")
        rec = json.loads(z.read("receipt.json"))
        if rec["cycle_utc"] != "2026-12-18T06:00:00Z" or rec["product"] != "ifs/0p25/oper/fc":
            raise ValueError("baseline identity mismatch")
        out = {}
        for step in STEPS:
            name = f"step{step}.index"
            if z.getinfo(name).file_size > MAX_INDEX:
                raise ValueError("baseline index too large")
            raw = z.read(name)
            if digest(raw) != rec["fields"][str(step)]["index_sha256"]:
                raise ValueError("baseline index digest mismatch")
            out[step] = summarize(raw, step)
    return out


def run(archive, out, get=fetch_index):
    old = baseline(archive)
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    stopped = False
    attempts = 0
    for step in STEPS:
        url = ROOT + f"20261218060000-{step}h-oper-fc-pl.index"
        row = {"baseline": old[step], "url": url, "state": "UNKNOWN",
               "added_candidate_levels_hpa": None}
        results[str(step)] = row
        if stopped:
            row["state"] = "NOT_REQUESTED_AFTER_RATE_LIMIT"
            continue
        attempts += 1
        try:
            raw = get(url)
            if not raw or len(raw) > MAX_INDEX:
                raise ValueError("invalid index size")
            (out / f"step{step}-0p1.index").write_bytes(raw)
            new = summarize(raw, step)
            row.update(state="INDEX_VERIFIED", fine=new,
                       added_candidate_levels_hpa=sorted(set(new["candidate_levels_hpa"]) -
                                                         set(old[step]["candidate_levels_hpa"])))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            code = getattr(exc, "code", None)
            row.update(error_type=type(exc).__name__, http_status=code)
            stopped = code == 429
    result = {"schema": "alp-ifs-grid-index-comparison/1", "cycle_utc": "2026-12-18T06:00:00Z",
              "baseline_archive_sha256": BASELINE_SHA, "index_attempts": attempts,
              "steps": results, "scope": "index only; no forecast field decoding",
              "operational_release_ready": False}
    (out / "receipt.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: {n: v.get(n) for n in ("state", "http_status", "added_candidate_levels_hpa")}
                      for k, v in results.items()}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    run(args.baseline, args.out)


if __name__ == "__main__":
    main()
