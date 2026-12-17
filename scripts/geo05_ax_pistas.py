#!/usr/bin/env python3
"""AX-E6e: join frozen piste geometry, controlled OSM associations and shadow weather."""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

import geo05_ax_acoplamiento as ac
import geo05_ax_microclima as ax


def unique(rows, key):
    result = {}
    for row in rows:
        ident = row[key]
        if ident in result:
            raise ValueError(f"Duplicate identifier: {ident}")
        result[ident] = row
    return result


def build(geo, graph, weather, retention=None):
    if weather.get("kind") not in ("SHADOW", "SYNTHETIC"):
        raise ValueError("Unlabelled meteorology")
    times = weather["times"]
    ac.validate_axis(times)
    features = geo["features"]
    pistes = unique([f["properties"] for f in features
                     if f["properties"]["capa"] == "pista"], "osm_id")
    cannons = unique([f["properties"] for f in features
                      if f["properties"]["capa"] == "canon"], "osm_id")
    meteo = unique(weather["assets"], "id")
    if set(cannons) != set(meteo):
        raise ValueError("Meteorological inventory mismatch")
    nodes = unique(graph["nodes"], "id")
    result = {k: {"osm_id": k, "name": p.get("nombre") or None,
                  "difficulty": p.get("dificultad") or None,
                  "controlled_assets": [], "ambiguous_candidates": [],
                  "length_m": 0.0, "vertices": set(),
                  "official_open": None, "official_snowmaking_coverage": None}
              for k, p in pistes.items()}
    for edge in graph["edges"]:
        r = result[edge["way"]]
        r["length_m"] += edge["length_m"]
        r["vertices"].update((edge["u"], edge["v"]))
    states = Counter()
    for ident, c in cannons.items():
        state = c.get("pista_estado")
        candidates = c.get("pista_candidatas", [])
        if not isinstance(candidates, list) or not set(candidates).issubset(pistes):
            raise ValueError("Invalid association candidates")
        if state == "asociada_controlada":
            if len(candidates) != 1:
                raise ValueError("Controlled association must be unique")
            result[candidates[0]]["controlled_assets"].append(ident)
        elif state == "ambigua":
            if len(candidates) < 2:
                raise ValueError("Ambiguous association missing alternatives")
            for candidate in candidates:
                result[candidate]["ambiguous_candidates"].append(ident)
        elif state != "sin_pista":
            raise ValueError("Unexpected association state")
        states[state] += 1
    ret = {}
    if retention is not None:
        if retention.get("kind") != weather["kind"] or retention.get("issued_utc") != weather.get("issued_utc"):
            raise ValueError("Retention source mismatch")
        ret = unique(retention["scenarios"]["central"]["assets"], "id")
        if set(ret) != set(cannons):
            raise ValueError("Retention inventory mismatch")
    models = sorted({m for a in meteo.values() for m in a["tw_by_model_c"]})
    for r in result.values():
        ids = r["controlled_assets"]
        for ident in ids:
            for series in meteo[ident]["tw_by_model_c"].values():
                if len(series) != len(times):
                    raise ValueError("Misaligned weather")
        z = [nodes[n]["z_m"] for n in r.pop("vertices")]
        r["elevation_m"] = {"min": min(z), "max": max(z)} if z and all(ax.finite(v) for v in z) else None
        r["weather_by_model"] = {}
        for m in models:
            summaries = []
            for i in range(len(times)):
                values = [meteo[a]["tw_by_model_c"][m][i] for a in ids
                          if m in meteo[a]["tw_by_model_c"] and ax.finite(meteo[a]["tw_by_model_c"][m][i])]
                summaries.append({"tw_median_c": statistics.median(values) if values else None,
                                  "valid_assets": len(values), "associated_assets": len(ids)})
            r["weather_by_model"][m] = summaries
        r["retention_central_72h_pct"] = None
        r["retention_valid_assets"] = 0
        if ret:
            medians = []
            for a in ids:
                vals = [m["72"]["retained_pct"] for m in ret[a]["models"].values()
                        if m.get("72") is not None and ax.finite(m["72"]["retained_pct"])]
                if vals:
                    medians.append(statistics.median(vals))
            r["retention_central_72h_pct"] = statistics.median(medians) if medians else None
            r["retention_valid_assets"] = len(medians)
    return {"kind": weather["kind"], "issued_utc": weather.get("issued_utc"),
            "times": times, "pistes": list(result.values()), "association_counts": dict(states),
            "summary": {"piste_ways": len(pistes), "assets": len(cannons),
                        "ways_with_controlled_assets": sum(bool(r["controlled_assets"]) for r in result.values()),
                        "ways_with_ambiguous_candidates": sum(bool(r["ambiguous_candidates"]) for r in result.values())},
            "limitations": ["Controlled association is an uncalibrated geometric proxy, not verified machine coverage",
                            "Weather summarizes associated assets only, not whole piste weather",
                            "Ambiguous candidates excluded from weather and retention aggregates",
                            "No associated assets means UNKNOWN, not zero snowmaking",
                            "Retention is standardized hypothetical layer, not actual snow depth",
                            "No operational opening inference; ODbL © OpenStreetMap contributors"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("geojson", "graph", "weather", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--retention", type=Path)
    a = parser.parse_args()
    raw = {k: getattr(a,k).read_bytes() for k in ("geojson","graph","weather")}
    if a.retention:
        raw["retention"] = a.retention.read_bytes()
        if json.loads(raw["retention"]).get("source_sha256") != hashlib.sha256(raw["weather"]).hexdigest():
            raise ValueError("Retention weather hash mismatch")
    data = {k: json.loads(v) for k,v in raw.items()}
    if data["graph"].get("source_sha256") != hashlib.sha256(raw["geojson"]).hexdigest():
        raise ValueError("Graph geography hash mismatch")
    report = build(data["geojson"], data["graph"], data["weather"], data.get("retention"))
    if report["summary"]["piste_ways"] != 109 or report["summary"]["assets"] != 141:
        raise ValueError("Frozen inventory changed")
    report["source_sha256"] = {k: hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False),encoding="utf-8")
    print(json.dumps({"summary":report["summary"],"association_counts":report["association_counts"]}))


if __name__ == "__main__":
    main()
