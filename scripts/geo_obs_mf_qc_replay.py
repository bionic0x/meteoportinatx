"""Offline audit of the pinned spring Météo-France originals (private input only)."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import zipfile

from geo_obs_mf_qc_shadow import classify, VARIABLES, SOURCE

PIN = "a9b8b7df51b3313e6bf4650f95e0da606c4e861f151eef653f6e3ff18a22ffab"
FILES = {
    "09": ("9f1320ee6db427f186d361f8398041474556d469222f878f3bef197576e06fa2", 7150549),
    "66": ("1b93f925f20bee8dc6283ebc8e286272a738e7b56a2ab9fd3a32fc22bdb6a84d", 14151585),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def audit(root):
    path = root / "geo-obs-30-private-50613799172.zip"
    require(path.stat().st_size == 3426 and digest(path.read_bytes()) == PIN, "source ZIP identity")
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None and len(z.namelist()) == 1, "source ZIP structure")
        old = json.loads(z.read(z.namelist()[0]))
    receipt = old.pop("sha256_receipt")
    require(digest(canonical(old)) == receipt, "source canonical receipt")
    out = {"schema": "mf-hourly-qc-shadow/0.1", "source_receipt_sha256": receipt,
           "source_zip_sha256": PIN, "source_semantics": SOURCE,
           "ledger_eligible": False, "physical_validation": False,
           "scope": "Provider QC only, exact original case roster and UTC labels; no aggregation interval certification or representativeness.",
           "departments": {}, "case_station": []}
    for dept, (sha, size) in FILES.items():
        path = root / (sha + ".csv.gz")
        require(path.stat().st_size == size and digest(path.read_bytes()) == sha, "gzip identity")
        lookup, expected, seen, counts, quality, nonmissing, valid = {}, {}, {}, {}, {}, {}, {}
        for case, stations in old["france"][dept]["candidates"].items():
            t = datetime.fromisoformat(old["reanalysis"][case]["era5"]["floor_utc"])
            require(t.utcoffset() == timedelta(0), "UTC labels")
            hours = {(t - timedelta(hours=i)).strftime("%Y%m%d%H") for i in range(25)}
            for st in stations:
                k = (case, st["station"])
                require(k not in expected, "duplicate station-case")
                expected[k], seen[k] = st, set()
                counts[k], quality[k] = ({v: Counter() for v in VARIABLES} for _ in range(2))
                nonmissing[k], valid[k] = Counter(), {v: set() for v in VARIABLES}
                for hour in hours:
                    lookup.setdefault((st["station"], hour), []).append(k)
        total = 0
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream, delimiter=";"):
                total += 1
                require(total <= 3000000, "row cap")
                code, hour = row["NUM_POSTE"], row["AAAAMMJJHH"]
                require(len(code) == 8 and code.startswith(dept), "station code")
                for k in lookup.get((code, hour), []):
                    require(hour not in seen[k], "duplicate station/hour")
                    seen[k].add(hour)
                    st = expected[k]
                    require(tuple(map(float, (row["LAT"], row["LON"], row["ALTI"]))) ==
                            (st["lat"], st["lon"], st["altitude_m"]), "station geometry")
                    for v in VARIABLES:
                        value, q = row[v], row["Q" + v]
                        status = classify(value, q, v)["status"]
                        counts[k][v][status] += 1
                        quality[k][v][q or "MISSING"] += 1
                        nonmissing[k][v] += int(bool(value.strip()))
                        if status == "PROVIDER_VALIDATED":
                            valid[k][v].add(hour)
        require(total == old["france"][dept]["rows"], "row count")
        for k, st in expected.items():
            require(len(seen[k]) == st["hours"], "returned labels")
            for v in VARIABLES:
                require(dict(quality[k][v]) == st["variables"][v]["qc"] and
                        nonmissing[k][v] == st["variables"][v]["nonmissing"], "source summary mismatch")
            out["case_station"].append({"dept": dept, "case": k[0], "station": k[1],
                "expected_labels": 25, "returned_labels": len(seen[k]),
                "variables": {v: dict(counts[k][v]) for v in VARIABLES},
                "validated_common_labels": len(set.intersection(*valid[k].values())),
                "complete_valid_context": all(len(valid[k][v]) == 25 for v in VARIABLES)})
        out["departments"][dept] = {"rows": total, "bytes": size, "sha256": sha, "gzip_crc_verified": True}
    out["aggregate"] = {v: dict(sum((Counter(s["variables"][v]) for s in out["case_station"]), Counter())) for v in VARIABLES}
    out["complete_contexts"] = sum(s["complete_valid_context"] for s in out["case_station"])
    out["sha256_receipt"] = digest(canonical(out))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(audit(a.root), f, indent=2, allow_nan=False)
        f.write("\n")
