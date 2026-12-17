#!/usr/bin/env python3
"""ALP-09: private content-addressed archive and prospective validation pilot."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
HOSTS = {"masella": {"masella.com", "www.masella.com"},
         "la-molina": {"pirineu365.cat", "www.pirineu365.cat"}}
TARGETS = {"piste_open", "lift_open", "lift_wind_stop"}


def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(timezone.utc)


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), allow_nan=False)+"\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def private_root(root):
    root = Path(root).resolve()
    if root == ROOT or ROOT in root.parents:
        raise ValueError("archive must be outside repository")
    return root


def archive(root, raw):
    """Preserve exact bytes; no replacement, verify existing content."""
    root = private_root(root)
    key = sha(raw)
    folder = root / "objects" / key[:2]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / key
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
        temp = Path(f.name)
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    try:
        try:
            os.link(temp, target)
        except FileExistsError:
            if target.read_bytes() != raw:
                raise ValueError("archive corruption")
    finally:
        temp.unlink()
    return key


def verify_objects(root):
    root = private_root(root)
    objects = root / "objects"
    if not objects.is_dir():
        return {"objects": 0, "integrity": "EMPTY"}
    count = 0
    for p in objects.glob("*/*"):
        if not p.is_file() or p.parent.name != p.name[:2] or sha(p.read_bytes()) != p.name:
            raise ValueError("archive integrity failure")
        count += 1
    return {"objects": count, "integrity": "VERIFIED" if count else "EMPTY"}


def identity(r):
    if (r.get("domain") not in HOSTS or r.get("target") not in TARGETS
            or not isinstance(r.get("asset_id"), str) or not r["asset_id"]
            or not isinstance(r.get("event_id"), str) or not r["event_id"]):
        raise ValueError("invalid target identity")
    start, end = stamp(r["valid_from"]), stamp(r["valid_to"])
    if start >= end:
        raise ValueError("empty validity interval")
    return (r["domain"], r["asset_id"], r["target"], r["event_id"], start.isoformat(), end.isoformat())


def forecast(r, captured):
    identity(r)
    if type(r.get("prediction")) is not bool:
        raise ValueError("binary prediction required")
    if r.get("baseline") is not None and type(r["baseline"]) is not bool:
        raise ValueError("invalid baseline")
    issued, start = stamp(r["issued_at"]), stamp(r["valid_from"])
    if issued > captured:
        raise ValueError("future issue")
    if not isinstance(r.get("model"), str) or not r["model"]:
        raise ValueError("model required")
    if not isinstance(r.get("evidence_sha256"), str) or len(r["evidence_sha256"]) != 64:
        raise ValueError("evidence digest required")
    return {**r, "captured_at": captured.isoformat(),
            "timing": "PROSPECTIVE" if issued < start and captured < start else "HINDCAST"}


def observation(r, captured):
    identity(r)
    url = urlsplit(r["source_url"])
    if url.scheme != "https" or url.hostname not in HOSTS[r["domain"]] or url.username or url.password:
        raise ValueError("official operator URL required")
    if stamp(r["valid_to"]) > captured:
        raise ValueError("observation window has not ended")
    if type(r.get("value")) is not bool or r.get("evidence_kind") != "operator_explicit":
        raise ValueError("explicit operator binary label required")
    if r["target"] == "lift_wind_stop" and r.get("reason") != ("wind" if r["value"] else "explicit_no_wind_stop"):
        raise ValueError("wind reason not established")
    if not isinstance(r.get("evidence_sha256"), str) or len(r["evidence_sha256"]) != 64:
        raise ValueError("evidence digest required")
    return {**r, "captured_at": captured.isoformat()}


def register(root, kind, r, evidence):
    """Private local receipt. Clock and labels are caller-controlled, not notarized."""
    if sha(evidence) != r.get("evidence_sha256"):
        raise ValueError("evidence hash mismatch")
    now = datetime.now(timezone.utc)
    record = forecast(r, now) if kind == "forecast" else observation(r, now)
    archive(root, evidence)
    return archive(root, canonical({"kind": kind, "record": record}))


def score(forecasts, observations):
    """Descriptive exact-window pairing, no skill or calibration claim."""
    obs = {}
    for o in observations:
        obs.setdefault(identity(o), []).append(o)
    pairs, exclusions, counts = [], Counter(), Counter()
    seen = set()
    for f in forecasts:
        key = identity(f)
        fid = (key, f["model"], stamp(f["issued_at"]))
        if fid in seen:
            raise ValueError("duplicate forecast identity")
        seen.add(fid)
        if f.get("timing") != "PROSPECTIVE" or stamp(f["captured_at"]) >= stamp(f["valid_from"]) or stamp(f["issued_at"]) >= stamp(f["valid_from"]):
            exclusions["not_prospective"] += 1
            continue
        candidates = obs.get(key, [])
        if len(candidates) != 1:
            exclusions["no_label" if not candidates else "ambiguous_label"] += 1
            continue
        o = candidates[0]
        if stamp(o["captured_at"]) < stamp(o["valid_to"]):
            exclusions["premature_label"] += 1
            continue
        # Revalidate semantics rather than relying on a green acquisition workflow.
        observation(o, stamp(o["captured_at"]))
        x, y = f["prediction"], o["value"]
        if type(x) is not bool:
            raise ValueError("invalid prediction")
        counts["TP" if x and y else "FP" if x else "FN" if y else "TN"] += 1
        pairs.append({"key": list(key), "model": f["model"], "prediction": x, "observed": y})
    return {"pairs": len(pairs), "independent_event_ids": len({p["key"][3] for p in pairs}),
            "contingency": {k: counts[k] for k in ("TP","FP","FN","TN")},
            "exclusions": dict(exclusions), "paired_records": pairs,
            "scientific_skill_verified": False, "calibration_status": "NOT_ESTABLISHED"}


def readiness(dashboard, reports):
    if dashboard.get("schema") != "alp-dashboard/1" or dashboard.get("mode") != "historical_experimental":
        raise ValueError("invalid laboratory bundle")
    if reports.get("schema") != "alp-operator-capture/1":
        raise ValueError("invalid report capture")
    parsed = [r["domain"] for r in reports["records"] if r.get("state") == "parsed" and r.get("report")]
    return {"schema": "alp-release-gates/1", "historical_lab_bundle": True,
            "operator_parsed_domains": parsed, "operator_live_labels_verified": False,
            "archive_persistence_verified": False, "prospective_pairs_verified": 0,
            "operational_graph_ready": False, "calibration_verified": False,
            "operational_release_ready": False,
            "reason": "Historical replay is not prospective verification; no authenticated labels or durable store receipt."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("archive")
    a.add_argument("--root", type=Path, required=True)
    a.add_argument("files", nargs="+", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("--root", type=Path, required=True)
    for kind in ("forecast", "observation"):
        q = sub.add_parser(kind)
        q.add_argument("--root", type=Path, required=True)
        q.add_argument("--record", type=Path, required=True)
        q.add_argument("--evidence", type=Path, required=True)
    r = sub.add_parser("readiness")
    for k in ("dashboard","reports","out"):
        r.add_argument("--"+k, type=Path, required=True)
    a = p.parse_args()
    if a.cmd == "archive":
        result = {str(f): archive(a.root, f.read_bytes()) for f in a.files}
    elif a.cmd == "verify":
        result = verify_objects(a.root)
    elif a.cmd in ("forecast", "observation"):
        result = {"receipt": register(a.root,a.cmd,json.loads(a.record.read_bytes()),a.evidence.read_bytes())}
    else:
        result = readiness(json.loads(a.dashboard.read_bytes()),json.loads(a.reports.read_bytes()))
        a.out.parent.mkdir(parents=True,exist_ok=True)
        a.out.write_bytes(canonical(result))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))


if __name__ == "__main__":
    main()
