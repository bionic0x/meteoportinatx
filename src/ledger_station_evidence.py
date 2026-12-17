"""A1.2b: read-only MF HOR station evidence probe; not a forecast ledger writer.

Downloads only the open MF product and station sheets. In ephemeral CI outputs
aggregate coverage and document hashes, never observation values or PDF bytes.
A local operator can retain original bytes in a new private evidence directory.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ledger_station_catalog import load_candidates
from mf_obs import candidate_urls, ATTRIBUTION, UA

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("T", "RR1", "FXI3S", "FXI")
SHEETS = "https://donneespubliques.meteofrance.fr/metadonnees_publiques/fiches/fiche_{}.pdf"
QC = {"0", "1"}
LIMIT = 128 * 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def iso(t):
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


def utc_hour(now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("timezone-aware clock required")
    return now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def fetch_bytes(url, *, limit=LIMIT):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=90) as r:
        raw = r.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("empty or oversized response")
    return raw


def finite(s):
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def audit_rows(raw, ids, start, end, now):
    """Fixed 72 UTC labels; count duplicates as excluded, not extra samples.

    Counts describe availability/QC codes only, not compatible scoring windows.
    Neither historical FXI nor the new FXI3S field is promoted to gust pairs.
    """
    if any(t != utc_hour(t) for t in (start, end)) or end - start != timedelta(hours=72):
        raise ValueError("expected 72 complete UTC hourly labels")
    expected = {start + timedelta(hours=i) for i in range(72)}
    rows = {sid: defaultdict(list) for sid in ids}
    latest = dict.fromkeys(ids)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z, io.TextIOWrapper(z, encoding="utf-8-sig", errors="strict") as f:
        reader = csv.DictReader(f, delimiter=";")
        columns = set(reader.fieldnames or [])
        if not {"NUM_POSTE", "AAAAMMJJHH", "LAT", "LON", "ALTI"} <= columns:
            raise ValueError("unrecognized MF HOR columns")
        cutoff = start.strftime("%Y%m%d%H")
        for r in reader:
            sid, label = r.get("NUM_POSTE"), r.get("AAAAMMJJHH")
            if sid not in rows or not label or label < cutoff:
                continue
            try:
                t = datetime.strptime(label, "%Y%m%d%H").replace(tzinfo=UTC)
            except ValueError:
                continue
            if t > now:
                continue
            if latest[sid] is None or t > latest[sid]:
                latest[sid] = t
            if t in expected:
                rows[sid][t].append(r)
    result = {}
    for sid, times in rows.items():
        stats = {}
        for name in FIELDS:
            present = name in columns and "Q" + name in columns
            codes = Counter()
            good = invalid = absent = dup = 0
            for t in expected:
                rr = times.get(t, [])
                if not rr:
                    absent += 1
                    continue
                if len(rr) != 1:
                    dup += 1
                    continue
                r = rr[0]
                v = finite(r.get(name))
                q = (r.get("Q" + name) or "").strip() if present else ""
                codes[q if q in {"0", "1", "2", "9"} else "OTHER_OR_MISSING"] += 1
                if not present or v is None or (name != "T" and v < 0):
                    invalid += 1
                elif q in QC:
                    good += 1
            stats[name] = {"columns_present": present, "qc01_unique": good,
                           "missing_labels": absent, "duplicate_labels": dup,
                           "invalid_or_missing_value": invalid,
                           "qc_codes": dict(sorted(codes.items())),
                           "fraction_qc01": round(good / 72, 4),
                           "coverage_threshold_met": good >= 58}
        locs = set()
        for rr in times.values():
            for r in rr:
                loc = tuple(finite(r.get(k)) for k in ("LAT", "LON", "ALTI"))
                if all(v is not None for v in loc):
                    locs.add(loc)
        result[sid] = {"latest_label_at": iso(latest[sid]) if latest[sid] else None,
                       "location_versions_in_sample": [list(x) for x in sorted(locs)],
                       "fields": stats}
    return result


def sheet_receipt(raw):
    if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:
        raise ValueError("not a complete PDF")
    return {"sha256": digest(raw), "size_bytes": len(raw), "status": "BYTES_CAPTURED_UNREVIEWED"}


def probe(now, *, get=fetch_bytes, private_dir=None, root=ROOT, sheets=True):
    catalogue = load_candidates(root)
    candidates = [s for s in catalogue["stations"] if s["source_policy"] == "mf-hor-v1"]
    by_dept = defaultdict(list)
    for s in candidates:
        by_dept[s["provider_station_id"][:2]].append(s["provider_station_id"])
    # Fixed lag relative to clock, not a moving window chosen from stale observations.
    end = utc_hour(now) - timedelta(hours=48)
    start = end - timedelta(hours=72)
    report = {"kind": "A1_MF_EVIDENCE_PROBE", "schema": 1, "as_of": iso(now),
              "label_start_inclusive": iso(start), "label_end_exclusive": iso(end),
              "maturation_lag_hours": 48, "expected_labels": 72,
              "attribution": ATTRIBUTION, "g1": "PENDING", "eligible_stations": 0,
              "campaign_started": False, "private_originals_retained": private_dir is not None,
              "catalog_sha256": digest((Path(root) / "docs/datos/ledger-a1/stations.candidates.v1.json").read_bytes()),
              "departments": {}, "sheets": {}, "stations": {}}
    if private_dir is not None:
        private_dir = Path(private_dir).resolve()
        if private_dir.is_relative_to(Path(root).resolve()):
            raise ValueError("private evidence must be outside repository")
        private_dir.mkdir(mode=0o700, parents=False, exist_ok=False)

    def retain(name, raw):
        if private_dir is not None:
            with (private_dir / name).open("xb") as f:
                f.write(raw)

    for dept, ids in sorted(by_dept.items()):
        errors = []
        # At a year boundary try the file covering the fixed window as well as current.
        urls = list(dict.fromkeys(candidate_urls(dept, end) + candidate_urls(dept, now)))
        for url in reversed(urls):
            try:
                raw = get(url)
                audited = audit_rows(raw, ids, start, end, now)
            except Exception as exc:
                errors.append({"url": url, "error_type": type(exc).__name__})
                continue
            # A syntactically valid but stale file must not masquerade as current.
            if not any(x["latest_label_at"] for x in audited.values()):
                errors.append({"url": url, "error_type": "NO_RECENT_LABELS"})
                continue
            retain(f"hor-{dept}.csv.gz", raw)
            report["departments"][dept] = {"status": "CAPTURED", "url": url,
                                           "sha256": digest(raw), "size_bytes": len(raw),
                                           "attempt_errors": errors}
            report["stations"].update(audited)
            break
        else:
            report["departments"][dept] = {"status": "UNKNOWN", "attempt_errors": errors}
            for sid in ids:
                report["stations"][sid] = {"status": "SOURCE_UNAVAILABLE"}
    for s in candidates:
        sid = s["provider_station_id"]
        url = SHEETS.format(sid)
        entry = {"url": url, "status": "NOT_REQUESTED"}
        if sheets:
            try:
                raw = get(url)
                entry.update(sheet_receipt(raw))
                retain(f"sheet-{sid}.pdf", raw)
            except Exception as exc:
                entry.update(status="UNKNOWN", error_type=type(exc).__name__)
        report["sheets"][sid] = entry
    report["non_mf"] = [{"station_id": s["station_id"], "status": "NOT_REQUESTED_PERMISSION_PENDING"}
                        for s in catalogue["stations"] if s["source_policy"] != "mf-hor-v1"]
    if private_dir is not None:
        retain("receipt.json", (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-dir", type=Path, help="new directory outside repo; otherwise ephemeral")
    parser.add_argument("--no-sheets", action="store_true")
    args = parser.parse_args()
    report = probe(datetime.now(UTC), private_dir=args.private_dir, sheets=not args.no_sheets)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    # Network/format failure is visible, not evidence of a null weather event.
    return 0 if all(d["status"] == "CAPTURED" for d in report["departments"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
