"""Frozen OSM candidate strata and deterministic pilot selection; non-operational."""
import argparse
import json
import math
from collections import defaultdict, Counter
from pathlib import Path
from statistics import median
from geo05_grandvalira_audit import OSM, blob_id, read_csv

PIN = "9697ba1f1ec7fd827e23e1fe4fc6991870b524b1"
SOURCE = OSM / "grandvalira-canones-relieve.csv"
ASPECTS = ("N", "E", "S", "W")
ASSOCIATIONS = ("ambigua", "asociada_controlada", "sin_pista")


def classify(z, slope, aspect):
    if not all(math.isfinite(x) for x in (z, slope, aspect)):
        raise ValueError("nonfinite terrain")
    if not 0 <= slope <= 90 or not 0 <= aspect <= 360:
        raise ValueError("invalid terrain")
    lower = math.floor(z / 200) * 200
    direction = "FLAT" if slope < 5 else ASPECTS[int(((aspect + 45) % 360) // 90)]
    return lower, direction


def choose(rows):
    middle = median(x[1] for x in rows)
    return min(rows, key=lambda x: (abs(x[1] - middle), x[0]))[0]


def build(rows):
    groups = defaultdict(list)
    ids = set()
    for row in rows:
        ident = row["osm_id"]
        association = row["pista_estado"]
        if not ident or ident in ids or association not in ASSOCIATIONS:
            raise ValueError("invalid or duplicate candidate identity/association")
        ids.add(ident)
        z, slope, aspect = (float(row[k]) for k in ("dem_z", "dem_pendiente", "dem_orientacion"))
        groups[classify(z, slope, aspect)].append((ident, z, association))
    strata = []
    for (lower, direction), entries in sorted(groups.items()):
        controlled = [x for x in entries if x[2] == "asociada_controlada"]
        strata.append({"lower_m": lower, "upper_m": lower + 200, "aspect": direction,
                       "candidate_count": len(entries),
                       "association_counts": dict(Counter(x[2] for x in entries)),
                       "pilot_all": choose(entries),
                       "pilot_controlled": choose(controlled) if controlled else None})
    return {"schema": "geo05-grandvalira-strata/1", "operational": False,
            "actual_gun_inventory": None, "sector_assignment": None,
            "hydraulic_connectivity": None, "candidate_count": len(ids),
            "strata_count": len(strata),
            "controlled_strata_count": sum(s["pilot_controlled"] is not None for s in strata),
            "strata": strata,
            "limitations": ["Archived OSM candidates, not installed or verified operational assets.",
                            "200 m elevation bands, slope <5 degrees treated as flat; cardinal aspect bins.",
                            "Pilot is nearest median elevation with OSM ID tie-break, not representative sampling.",
                            "Controlled association is geometric only; no hydraulic or sector inference."]}


def run(path):
    if blob_id(path) != PIN:
        raise ValueError("frozen candidate CSV blob mismatch")
    result = build(read_csv(path))
    if (result["candidate_count"], result["strata_count"], result["controlled_strata_count"]) != (573, 17, 11):
        raise ArithmeticError("frozen strata counts differ")
    return dict(result, source_blob_sha1=PIN)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=SOURCE)
    args = p.parse_args()
    print(json.dumps(run(args.source), indent=2, allow_nan=False))
