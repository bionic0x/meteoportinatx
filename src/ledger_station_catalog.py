"""A1.2: deterministic candidate inventory and fail-closed admission audit.

Candidate metadata is not an authoritative active station manifest. No network
requests, observation acquisition, or campaign activation here.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value, lo, hi):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and lo <= value <= hi)


def _digest(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def load_candidates(root):
    root = Path(root)
    path = root / "docs/datos/ledger-a1/stations.candidates.v1.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    if d.get("schema") != 1 or d.get("kind") != "A1_CANDIDATE_CATALOG":
        raise ValueError("not a candidate catalogue")
    for rel, expected in d["evidence_sha256"].items():
        p = (root / rel).resolve()
        if not p.is_relative_to(root.resolve()) or not _digest(expected) or _sha(p) != expected:
            raise ValueError("candidate evidence mismatch: " + rel)
    seen = set()
    for s in d["stations"]:
        sid = s["station_id"]
        if sid in seen or s["source_policy"] not in d["policies"]:
            raise ValueError("duplicate station or unknown policy")
        if s.get("eligibility") != "PENDING":
            raise ValueError("candidate catalogue cannot admit stations")
        seen.add(sid)
        for key, lo, hi in (("lat", -90, 90), ("lon", -180, 180), ("alt_m", -500, 9000)):
            if s[key] is not None and not _finite(s[key], lo, hi):
                raise ValueError("invalid candidate coordinate/elevation: " + sid)
        if d["evidence_sha256"].get(s["metadata_origin"]) != s["metadata_sha256"]:
            raise ValueError("unlinked metadata: " + sid)
        for v in s["historical_coverage"].values():
            if not _finite(v["mean_completeness"], 0, 1):
                raise ValueError("invalid coverage")
    return d


def candidate_blockers(station, policy, variable):
    """Explain blockers; never promote historical coverage to current QC."""
    missing = []
    for key in ("lat", "lon", "alt_m", "altitude_datum", "station_version", "active_from"):
        if station.get(key) is None:
            missing.append("MISSING_" + key.upper())
    if not _digest(station.get("station_sheet_sha256")):
        missing.append("NO_VERIFIED_STATION_SHEET")
    if not _finite(station.get("instrument_height_m", {}).get(variable), 0, 100):
        missing.append("NO_INSTRUMENT_HEIGHT")
    if policy.get("license_status") != "VERIFIED_PRODUCT":
        missing.append("LICENSE_PENDING")
    if not policy.get("qc_accept") or not policy.get("qc_field_by_variable", {}).get(variable):
        missing.append("QC_PENDING")
    spec = policy.get("variables", {}).get(variable)
    if not spec:
        missing.append("VARIABLE_UNREVIEWED")
    elif spec.get("status") != "VERIFIED":
        missing.append(spec.get("status", "WINDOW_PENDING"))
    # This catalogue contains no direct recent sampling evidence. Even if
    # historical availability is 100%, do not qualify it as a valid station.
    missing.append("RECENT_QC_COVERAGE_NOT_VERIFIED")
    missing.append("CANDIDATE_NOT_FROZEN")
    return sorted(set(missing))


def audit_catalog(root):
    d = load_candidates(root)
    report = []
    for s in d["stations"]:
        p = d["policies"][s["source_policy"]]
        for variable in ("temperature_c", "precipitation_mm", "wind_gust_mps"):
            report.append({"station_id": s["station_id"], "variable": variable,
                           "status": "BLOCKED", "reasons": candidate_blockers(s, p, variable)})
    return {"g1": "PENDING", "eligible": 0, "candidates": len(d["stations"]),
            "variable_audit": report, "campaign_started": False}


if __name__ == "__main__":
    print(json.dumps(audit_catalog(Path(__file__).resolve().parents[1]),
                     ensure_ascii=False, indent=2))
