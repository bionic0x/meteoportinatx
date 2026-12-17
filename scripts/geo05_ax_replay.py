#!/usr/bin/env python3
"""Replay the frozen GEO-05 OSM capture without network or mutation of the baseline."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from datetime import datetime
from pathlib import Path

import osm_estaciones as oe

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs/datos/innivacion/osm"
AX = "ax-3-domaines"


def ids_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return sorted(row["osm_id"] for row in csv.DictReader(stream))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replay(baseline, output):
    baseline, output = baseline.resolve(), output.resolve()
    require(not output.exists() and baseline not in output.parents,
            "Output must be a new directory outside the frozen baseline")
    source = baseline / "overpass-20261130.json.gz"
    packed = source.read_bytes()
    raw = gzip.decompress(packed)  # CRC and uncompressed size validated by gzip
    elements = json.loads(raw)["elements"]
    old = json.loads((baseline / "resumen.json").read_text(encoding="utf-8"))
    stamp = datetime.fromisoformat(old["metadata"]["consultado_utc"])
    require(stamp.tzinfo is not None, "Missing capture timezone")
    out, boundaries, outside, summary = oe.construir(elements, now=stamp)
    require(set(summary["estaciones"]) == set(old["estaciones"]) | {AX},
            "Unexpected change to station universe")
    for slug, record in old["estaciones"].items():
        require(summary["estaciones"][slug] == record, f"Historical summary changed: {slug}")
        for key in ("canones", "pistas"):
            actual = sorted(r["osm_id"] for r in out[slug][key])
            require(actual == ids_csv(baseline / f"{slug}-{key}.csv"),
                    f"Historical asset IDs changed: {slug}/{key}")
    ax = summary["estaciones"][AX]
    require(ax["limites_osm"] == ["way/860985207"], "Unexpected Ax boundary")
    require(ax["canones_osm"] == 141 and ax["pistas_osm"] == 109, "Ax replay count changed")
    ax_ids = sorted(r["osm_id"] for r in out[AX]["canones"])
    require(ax_ids == ids_csv(baseline / "fuera-de-limites.csv"),
            "Ax IDs differ from historically unassigned IDs")
    require(not outside, "Unassigned or ambiguous station assets remain")
    parsed = sorted(r["osm_id"] for r in oe.extraer(elements)[2])
    assigned = sorted(r["osm_id"] for d in out.values() for r in d["canones"])
    require(assigned == parsed and len(set(assigned)) == len(assigned),
            "Cannon conservation or uniqueness failure")
    tagged = {f"{e['type']}/{e['id']}" for e in elements
              if e.get("tags", {}).get("man_made") == "snow_cannon"}
    oe.escribir(output, out, boundaries, outside, summary)
    report = {
        "status": "PASS",
        "capture_utc": stamp.isoformat(),
        "archive_sha256": hashlib.sha256(packed).hexdigest(),
        "uncompressed_sha256": hashlib.sha256(raw).hexdigest(),
        "elements": len(elements),
        "raw_snow_cannon_tag_ids": len(tagged),
        "parsed_cannons": len(parsed),
        "raw_tag_ids_excluded_by_classifier": sorted(tagged - set(parsed)),
        "previous_resorts_unchanged": len(old["estaciones"]),
        "outside_before": old["fuera_de_limites"],
        "outside_after": len(outside),
        "ax": ax,
        "evidence_class": "C",
        "license": "ODbL",
        "attribution": "© OpenStreetMap contributors",
        "limitations": "OSM snapshot, not official inventory; piste association thresholds uncalibrated.",
    }
    (output / "replay-verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASE)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    replay(args.baseline, args.out_dir)


if __name__ == "__main__":
    main()
