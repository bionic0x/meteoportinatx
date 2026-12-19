#!/usr/bin/env python3
"""Read-only historic and recent XEMA pressure reference inventory; not scoring."""
import collections
import hashlib
import json
import math
import statistics
from pathlib import Path

from alp_xema import fetch

STATIONS = {"DP": "Das - Aeròdrom", "YA": "Puigcerdà",
            "YN": "Vielha - Elipòrt", "VS": "Lac Redon"}
PERIODS = {"historical": ("2026-01-01T00:00:00", "2026-01-08T00:00:00"),
           "recent": ("2026-12-11T00:00:00", "2026-12-18T00:00:00"),
           "february": ("2026-02-01T00:00:00", "2026-02-08T00:00:00"),
           "march": ("2026-03-01T00:00:00", "2026-03-08T00:00:00"),
           "november": ("2026-11-01T00:00:00", "2026-11-08T00:00:00"),
           "nov08": ("2026-11-08T00:00:00", "2026-11-15T00:00:00"),
           "nov15": ("2026-11-15T00:00:00", "2026-11-22T00:00:00"),
           "nov22": ("2026-11-22T00:00:00", "2026-11-29T00:00:00"),
           "nov29": ("2026-11-29T00:00:00", "2026-12-06T00:00:00"),
           "dec06": ("2026-12-06T00:00:00", "2026-12-11T00:00:00")}
EXPECTED = {"32": ("Temperatura", "°C"), "33": ("Humitat relativa", "%"),
            "34": ("Pressió atmosfèrica", "hPa")}


def eligible(sid, period):
    """Additional contrasts are limited to the valley–mountain pair."""
    return period in ("historical", "recent") or sid in ("YN", "VS")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def summarize(rows, station):
    if not isinstance(rows, list) or len(rows) >= 5000:
        raise ValueError("invalid or truncated capture")
    fields = collections.Counter()
    groups = collections.defaultdict(list)
    pressure = []
    for r in rows:
        code = str(r.get("codi_variable", ""))
        if r.get("codi_estacio") != station or code not in EXPECTED:
            raise ValueError("unexpected station or variable")
        if r.get("codi_base") != "SH":
            continue
        state = r.get("codi_estat") or "EMPTY"
        fields[code, state] += 1
        groups[r["data_lectura"], code].append(r)
        if code == "34" and state == "V":
            try:
                value = float(r["valor_lectura"])
                if math.isfinite(value) and 200 < value < 1100:
                    pressure.append(value)
            except (TypeError, ValueError, KeyError):
                pass
    valid_triples = 0
    for timestamp in {k[0] for k in groups}:
        items = [groups[timestamp, code] for code in EXPECTED]
        if all(len(x) == 1 and x[0].get("codi_estat") == "V" for x in items):
            try:
                t, rh, p = (float(x[0]["valor_lectura"]) for x in items)
                valid_triples += int(all(map(math.isfinite, (t, rh, p))) and -100 < t < 60
                                     and 0 < rh <= 100 and 200 < p < 1100)
            except (TypeError, ValueError, KeyError):
                continue
    return {"total_rows": len(rows),
            "by_variable_and_status": {f"{v}/{s}": n for (v, s), n in sorted(fields.items())},
            "unique_simultaneous_valid_triples": valid_triples,
            "pressure_v_hpa": {"n": len(pressure), "min": min(pressure),
                               "median": statistics.median(pressure), "max": max(pressure)} if pressure else None}


def main():
    out = Path("pressure-reference-evidence")
    out.mkdir(exist_ok=False)
    metadata, _ = fetch("4fb2-n3yi", {"$limit": "1000"})
    md = {str(r["codi_variable"]): (r["nom_variable"], r["unitat"]) for r in json.loads(metadata)}
    if any(md.get(k) != v for k, v in EXPECTED.items()):
        raise ValueError("unexpected XEMA metadata")
    (out / "variables.json").write_bytes(metadata)
    result = {"scope": "experimental inventory, no validated score or inferred pressure reference level",
              "metadata_sha256": digest(metadata), "results": {}}
    for sid in STATIONS:
        for period, (start, end) in PERIODS.items():
            if not eligible(sid, period):
                continue
            where = (f"codi_estacio = '{sid}' AND codi_variable in ('32','33','34') "
                     f"AND data_lectura >= '{start}' AND data_lectura < '{end}'")
            raw, _ = fetch("nzvn-apee", {"$where": where, "$order": "data_lectura,codi_variable",
                                         "$limit": "5000"})
            name = f"{sid}-{period}.json"
            (out / name).write_bytes(raw)
            result["results"][f"{sid}/{period}"] = {"start_utc": start, "end_utc_exclusive": end,
                "raw_file": name, "raw_sha256": digest(raw), **summarize(json.loads(raw), sid)}
    (out / "receipt.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
