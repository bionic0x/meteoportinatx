#!/usr/bin/env python3
"""Read-only inventory of native IFS pressure levels from the frozen GEO-05 archive."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ARCHIVE_SHA = "a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be"
STEPS = (9, 12)
PARAMS = ("t", "r", "q", "z", "gh")
TARGET = (650, 700, 750, 800, 850, 925, 1000)
MAX_INDEX = 2 * 1024 * 1024


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory(raw, step):
    if not raw or len(raw) > MAX_INDEX:
        raise ValueError("invalid index size")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    levels = {p: set() for p in PARAMS}
    for row in rows:
        if (row.get("date"), row.get("time"), row.get("stream"), row.get("type"),
            str(row.get("step"))) != ("20261218", "0600", "oper", "fc", str(step)):
            raise ValueError("unexpected cycle/product/lead")
        if row.get("levtype") != "pl" or row.get("param") not in PARAMS:
            continue
        p = row["param"]
        level = int(row["levelist"])
        if not 1 <= level <= 1100 or level in levels[p]:
            raise ValueError("invalid or duplicate pressure field")
        levels[p].add(level)
    if any(not v for v in levels.values()):
        raise ValueError("incomplete pressure inventory")
    joint = set.intersection(*levels.values())
    return {"index_sha256": sha(raw), "index_rows": len(rows),
            "levels_hpa": {p: sorted(v) for p, v in levels.items()},
            "joint_levels_hpa": sorted(joint),
            "target_availability": {str(n): ("PRESENT_IN_INDEX" if n in joint else
                                    "NOT_IN_ALL_REQUIRED_FIELDS") for n in TARGET},
            "target_absent_from_all": [n for n in TARGET if all(n not in v for v in levels.values())],
            "field_values_verified": False}


def audit(archive):
    if sha(archive.read_bytes()) != ARCHIVE_SHA:
        raise ValueError("frozen archive digest mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("archive CRC mismatch")
        rec = json.loads(z.read("receipt.json"))
        if rec["cycle_utc"] != "2026-12-18T06:00:00Z" or rec["product"] != "ifs/0p25/oper/fc":
            raise ValueError("archive identity mismatch")
        out = {}
        for step in STEPS:
            name = f"step{step}.index"
            if z.getinfo(name).file_size > MAX_INDEX:
                raise ValueError("oversized index")
            raw = z.read(name)
            if sha(raw) != rec["fields"][str(step)]["index_sha256"]:
                raise ValueError("index digest mismatch")
            out[str(step)] = inventory(raw, step)
    return {"schema": "alp-ifs-native-pressure-inventory/1",
            "source_archive_sha256": ARCHIVE_SHA,
            "cycle_utc": "2026-12-18T06:00:00Z",
            "product": "ifs/0p25/oper/fc", "steps_h": out,
            "scope": "index inventory only; no decoded pressure fields",
            "operational_release_ready": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.archive)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({step: {"joint_levels_hpa": row["joint_levels_hpa"],
                            "target_absent_from_all": row["target_absent_from_all"]}
                      for step, row in result["steps_h"].items()}))


if __name__ == "__main__":
    main()
