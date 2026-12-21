#!/usr/bin/env python3
"""Public SAR acquisition candidates and provider metadata; never infer definitive parent lineage."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from geo_obs_catalogue_crosswalk import Client, ENDPOINTS, COLLECTIONS, load_samples, match, parent_refs

BASE = ENDPOINTS["beta"]
BBOX = "1.50,42.24,2.08,42.68"
SAR = re.compile(r"^(S1[A-D])_(IW)_(GRD[A-Z0-9]*)_([A-Z0-9]+)_(\d{8}T\d{6})_(\d{8}T\d{6})_(\d{6})_([A-F0-9]{6})_([A-F0-9]{4})(?:_COG)?(?:\.SAFE)?$")
DERIVED = re.compile(r"^CLMS_WSI_(SWS|WDS)_060m_T31T[A-Z]{2}_(\d{8}T\d{6})_(S1[A-D])_V200$")


def utc(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def identity(name):
    m = SAR.fullmatch(name)
    return list(m.groups()[:8]) if m else None


def state(value):
    return {"ascending": "ASC", "descending": "DESC", "asc": "ASC", "desc": "DESC"}.get(str(value).lower(), "UNKNOWN")


def orbit(props):
    return {"direction": state(props.get("sat:orbit_state")),
            "relative_orbit": props.get("sat:relative_orbit"),
            "absolute_orbit": props.get("sat:absolute_orbit")}


def candidate_groups(features, platform, start, end):
    grouped = {}
    for item in features:
        name = item.get("id")
        key = identity(name) if isinstance(name, str) else None
        if key is None or key[0] != platform:
            continue
        t0 = dt.datetime.strptime(key[4], "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
        t1 = dt.datetime.strptime(key[5], "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
        if t0 > end or t1 < start:
            continue
        k = tuple(key)
        g = grouped.setdefault(k, {"acquisition_fingerprint": key, "representations": [], "orbit_metadata": []})
        if name not in g["representations"]:
            g["representations"].append(name)
            g["orbit_metadata"].append(orbit(item.get("properties", {})))
    return list(grouped.values())


def query(client, platform, t):
    start, end = t - dt.timedelta(minutes=2), t + dt.timedelta(minutes=2)
    params = {"collections": "sentinel-1-grd", "bbox": BBOX,
              "datetime": utc(start) + "/" + utc(end), "limit": 100}
    doc = client.get(BASE + "/search?" + urlencode(params))
    if not isinstance(doc, dict) or not isinstance(doc.get("features"), list):
        return {"status": "ERROR", "groups": []}
    feat = doc["features"]
    complete = not any(x.get("rel") == "next" for x in doc.get("links", []))
    groups = candidate_groups(feat, platform, start, end)
    return {"status": "COMPLETE" if complete else "TRUNCATED", "returned_items": len(feat),
            "groups": groups, "query_start_utc": utc(start), "query_end_utc": utc(end)}


def run(root, client):
    samples, hashes = load_samples(root)
    rows = []
    cache = {}
    for product in ("SWS", "WDS"):
        group = [r for r in samples if r["product"] == product]
        col = COLLECTIONS[product]
        params = {"collections": col, "ids": ",".join(r["name"] for r in group), "limit": 50}
        doc = client.get(BASE + "/search?" + urlencode(params))
        items = doc.get("features", []) if isinstance(doc, dict) else []
        for row in group:
            m = DERIVED.fullmatch(row["name"])
            if not m:
                raise ValueError("unexpected frozen SAR sample name")
            t = dt.datetime.strptime(m.group(2), "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc)
            platform = m.group(3)
            key = (platform, m.group(2))
            if key not in cache:
                cache[key] = query(client, platform, t)
            acquisition = cache[key]
            matches = [item for item in items if match(item, row, col)]
            item = matches[0] if len(matches) == 1 else {}
            props = item.get("properties", {})
            rr = {**row, "exact_clms_item_returned": len(matches) == 1,
                  "clms_property_keys": sorted(props),
                  "clms_link_relations": sorted({x.get("rel", "") for x in item.get("links", [])}),
                  "clms_asset_keys": sorted(item.get("assets", {})),
                  "clms_reported_orbit": orbit(props), "explicit_s1_references": parent_refs(item),
                  "candidate_search": acquisition, "orbit_direction": "UNKNOWN",
                  "lineage_status": "NOT_PROVEN"}
            candidates = acquisition["groups"]
            if acquisition["status"] == "COMPLETE":
                rr["candidate_acquisition_status"] = ("UNIQUE_CANDIDATE_NOT_LINEAGE" if len(candidates) == 1
                                                      else "MULTIPLE_CANDIDATES" if candidates else "NO_CANDIDATE")
            else:
                rr["candidate_acquisition_status"] = acquisition["status"]
            directions = {v["direction"] for g in candidates for v in g["orbit_metadata"]}
            relative = {v["relative_orbit"] for g in candidates for v in g["orbit_metadata"]}
            rr["candidate_direction_consensus"] = next(iter(directions)) if len(directions) == 1 and "UNKNOWN" not in directions and acquisition["status"] == "COMPLETE" else None
            rr["candidate_relative_orbit_consensus"] = next(iter(relative)) if len(relative) == 1 and None not in relative and acquisition["status"] == "COMPLETE" else None
            rows.append(rr)
    report = {"schema": "geo-obs-sar-acquisition-candidates/0.1", "ledger_eligible": False,
              "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "manifest_sha256": hashes,
              "rows": rows, "telemetry": client.telemetry,
              "summary": {"expected": 16, "exact_clms_items": sum(r["exact_clms_item_returned"] for r in rows),
                          "unique_candidate": sum(r["candidate_acquisition_status"] == "UNIQUE_CANDIDATE_NOT_LINEAGE" for r in rows),
                          "candidate_direction_consensus": sum(r["candidate_direction_consensus"] is not None for r in rows),
                          "explicit_parent_references": sum(bool(r["explicit_s1_references"]) for r in rows),
                          "clms_reported_direction": sum(r["clms_reported_orbit"]["direction"] != "UNKNOWN" for r in rows)},
              "note": "Time and bbox candidates, grouped by sensing interval/absolute orbit/datatake. SAFE/COG representations are not separate acquisitions. Candidate consensus is not complete lineage; WDS can also depend on optical inputs. No orbit promoted."}
    report["sha256_receipt"] = hashlib.sha256(json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    return report


def self_test():
    name = "S1D_IW_GRDH_1SDV_20261217T174625_20261217T174650_005948_00B7C1_6E81.SAFE"
    cog = "S1D_IW_GRDH_1SDV_20261217T174625_20261217T174650_005948_00B7C1_1502_COG.SAFE"
    assert identity(name) == identity(cog)
    assert identity("arbitrary") is None
    t = dt.datetime(2026, 12, 17, 17, 46, tzinfo=dt.timezone.utc)
    g = candidate_groups([{"id": name}, {"id": cog}], "S1D", t, t + dt.timedelta(minutes=1))
    assert len(g) == 1 and len(g[0]["representations"]) == 2
    assert not candidate_groups([{"id": name}], "S1C", t, t + dt.timedelta(minutes=1))
    print("SAR acquisition deduplication and platform/time checks PASS")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--root", type=Path, default=Path("docs/datos/geo-obs"))
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not a.out:
        p.error("--out required")
    report = run(a.root, Client())
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(report["summary"], sort_keys=True))
    return 0 if report["summary"]["exact_clms_items"] == 16 and all(r["candidate_search"]["status"] == "COMPLETE" for r in report["rows"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
