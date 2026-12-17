"""A1.2c: link actual aggregate receipt to candidate review; never admit automatically."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ledger_station_catalog import load_candidates
from ledger_station_evidence import fetch_bytes, sheet_receipt

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "docs/datos/ledger-a1/evidence/2026-12-17-mf-receipt.json"
CATALOG = "docs/datos/ledger-a1/stations.candidates.v1.json"
FIELDS = {"temperature_c": "T", "precipitation_mm": "RR1", "wind_gust_mps": "FXI3S"}
# Proposed audit thresholds, not a meteorological representativeness model.
MAX_LOCATION_M = 25.0
MAX_ALT_DIFF_M = 2.0


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def distance_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a[:2], *b[:2]))
    x = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(x)))


def utc(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.utcoffset() != timedelta(0):
        raise ValueError("receipt requires UTC")
    return t


def load_receipt(root=ROOT):
    root = Path(root)
    envelope = json.loads((root / RECEIPT).read_text(encoding="utf-8"))
    if envelope["kind"] != "A1_MF_AGGREGATE_CI_RECEIPT" or envelope["schema"] != 1:
        raise ValueError("unexpected evidence envelope")
    d = envelope["report"]
    if d["kind"] != "A1_MF_EVIDENCE_PROBE" or d["expected_labels"] != 72:
        raise ValueError("wrong probe")
    if d["catalog_sha256"] != sha((root / CATALOG).read_bytes()):
        raise ValueError("receipt/catalogue mismatch")
    start, end, asof = map(utc, (d["label_start_inclusive"], d["label_end_exclusive"], d["as_of"]))
    if end - start != timedelta(hours=72) or end > asof:
        raise ValueError("invalid receipt window")
    if d["eligible_stations"] != 0 or d["campaign_started"]:
        raise ValueError("probe cannot activate stations")
    return envelope


def review_queue(root=ROOT):
    cat = load_candidates(root)
    e = load_receipt(root)
    d = e["report"]
    rows = []
    for s in cat["stations"]:
        sid = s["provider_station_id"]
        mf = s["source_policy"] == "mf-hor-v1"
        station = d["stations"].get(sid, {}) if mf else {}
        sheet = d["sheets"].get(sid, {}) if mf else {}
        locs = station.get("location_versions_in_sample", [])
        delta = dz = None
        if len(locs) == 1 and all(s[k] is not None for k in ("lat", "lon", "alt_m")):
            delta = distance_m((s["lat"], s["lon"]), locs[0])
            dz = locs[0][2] - s["alt_m"]
        location = ("MATCH" if delta is not None and delta <= MAX_LOCATION_M and abs(dz) <= MAX_ALT_DIFF_M
                    else "CONFLICT" if delta is not None or len(locs) > 1 else "UNKNOWN")
        for variable, field in FIELDS.items():
            f = station.get("fields", {}).get(field)
            n = f["qc01_unique"] if f is not None else None
            if n is not None and (type(n) is not int or not 0 <= n <= 72):
                raise ValueError("invalid QC count")
            reasons = ["NOT_ACTIVE_MANIFEST", "ORIGINALS_NOT_EXTERNALLY_RESTORED",
                       "INSTRUMENT_HEIGHT_DATUM_AND_VERSION_UNREVIEWED"]
            if not mf:
                reasons.append("PERMISSION_AND_RECENT_EVIDENCE_PENDING")
            else:
                if n is None or n < 58:
                    reasons.append("QC_COVERAGE_INSUFFICIENT_OR_UNKNOWN")
                if location != "MATCH":
                    reasons.append("LOCATION_" + location)
                if sheet.get("status") != "BYTES_CAPTURED_UNREVIEWED":
                    reasons.append("SHEET_UNAVAILABLE")
                else:
                    reasons.append("SHEET_HASH_NOT_REVIEWED")
                if variable == "wind_gust_mps":
                    reasons.append("FXI3S_WINDOW_AND_SENSOR_STATUS_UNVERIFIED")
            rows.append({"station_id": s["station_id"], "variable": variable,
                         "qc01_unique": n, "coverage_pass": n is not None and n >= 58,
                         "location": location, "delta_horizontal_m": round(delta, 1) if delta is not None else None,
                         "delta_altitude_m": dz, "observed_locations": locs,
                         "sheet_sha256": sheet.get("sha256"), "status": "BLOCKED",
                         "reasons": reasons})
    return {"g1": "PENDING", "eligible_stations": 0, "campaign_started": False,
            "receipt_run": e["run_id"], "review_queue": rows}


def extract_instrument_lines(raw):
    """Text-layout review aid, never infers blank heights or certifies a PDF."""
    text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=raw,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True).stdout.decode("utf-8", "replace")
    matches = []
    keys = ("H. capteur", "SONDE THERMOMETRIQUE", "PLUVIOMETRE",
            "CAPTEUR VENT ULTRASONIQUE", "ANEMOMETRE", "PYLONE ANEMOMETRIQUE")
    for p, page in enumerate(text.split("\f"), 1):
        for line in page.splitlines():
            if any(k in line for k in keys):
                matches.append({"page": p, "line": line[:240]})
    return matches[:80]


def review_sheets(root=ROOT, get=fetch_bytes):
    d = load_receipt(root)["report"]
    result = {}
    for sid, sheet in d["sheets"].items():
        if sheet["status"] != "BYTES_CAPTURED_UNREVIEWED":
            continue
        try:
            raw = get(sheet["url"])
            actual = sheet_receipt(raw)
            if actual["sha256"] != sheet["sha256"]:
                result[sid] = {"status": "CHANGED_BYTES_REQUIRES_NEW_RECEIPT", "sha256": actual["sha256"]}
                continue
            result[sid] = {"status": "MATCHED_BYTES_TEXT_REVIEW_REQUIRED",
                           "sha256": actual["sha256"], "instrument_lines": extract_instrument_lines(raw)}
        except Exception as exc:
            result[sid] = {"status": "UNKNOWN", "error_type": type(exc).__name__}
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--review-sheets", action="store_true", help="refetch only previously captured open MF sheets")
    args = p.parse_args()
    out = review_queue()
    if args.review_sheets:
        out["sheet_review"] = review_sheets()
    print(json.dumps(out, ensure_ascii=False, indent=2))
