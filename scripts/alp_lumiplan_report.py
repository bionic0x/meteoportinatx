#!/usr/bin/env python3
"""Offline diagnostic reader of an operator bulletin; no scraping or public publication."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from alp_reports import text_of

SOURCE = "https://bulletin.lumiplan.pro/bulletin.php?lang=fr&pays=france&region=pyrenees&station=les-angles"
TZ = ZoneInfo("Europe/Paris")
MAX_BYTES = 4 * 1024 * 1024
MAX_AGE_H = 6


def parse(raw: bytes, now=None):
    if len(raw) > MAX_BYTES:
        raise ValueError("oversized bulletin")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("clock requires timezone")
    text = text_of(raw.decode("utf-8", errors="replace"))
    result = {"schema": "alp-lumiplan-diagnostic/1", "domain": "les_angles",
              "source_url": SOURCE, "evaluated_at": now.isoformat(),
              "raw_sha256": hashlib.sha256(raw).hexdigest(),
              "state": "UNKNOWN", "reason": "missing_identity",
              "operator_updated_at": None, "report": None,
              "semantic": "operator_declaration_not_live_verification"}
    # A generic weather widget is not an identifiable resort bulletin.
    if not re.search(r"BULLETIN\s+MÉTÉO\s*&\s*D['’]OUVERTURE\s+DU\s+DOMAINE", text, re.I):
        return result
    stamps = set(re.findall(r"Mise\s+à\s+jour\s+le\s+(\d{2}/\d{2}/\d{4})\s+à\s+(\d{2}:\d{2})", text, re.I))
    if len(stamps) != 1:
        result["reason"] = "missing_or_conflicting_update"
        return result
    day, hour = stamps.pop()
    try:
        local = datetime.strptime(day + " " + hour, "%d/%m/%Y %H:%M")
        stamp = local.replace(tzinfo=TZ)
        # Reject ambiguous DST folds and nonexistent wall-clock times.
        if stamp.utcoffset() != stamp.replace(fold=1).utcoffset():
            raise ValueError("ambiguous timestamp")
        if stamp.astimezone(timezone.utc).astimezone(TZ).replace(tzinfo=None) != local:
            raise ValueError("nonexistent timestamp")
    except ValueError:
        result["reason"] = "invalid_update"
        return result
    result["operator_updated_at"] = stamp.isoformat()
    age = (now - stamp).total_seconds() / 3600
    if not 0 <= age <= MAX_AGE_H or stamp.date() != now.astimezone(TZ).date():
        result["reason"] = "stale_or_future_update"
        return result
    # The observed page contains unlabeled counters and legend entries.
    # Do NOT infer opening from 0/0, total inventory, icons or legend text.
    # Only explicit adjacent opening labels are candidates; these patterns
    # have synthetic coverage and still require an authorized live sample.
    candidates = {}
    for key, label, maximum in (
        ("pistes_open_declared", r"Pistes\s+ouvertes", 500),
        ("lifts_running_declared", r"Remontées\s+mécaniques\s+ouvertes", 250),
        ("km_open_declared", r"Kilomètres\s+ouverts", 1000),
    ):
        vals = set()
        for a, b in re.findall(label + r"\s*[:：]\s*(\d+(?:[,.]\d+)?)\s*/\s*(\d+(?:[,.]\d+)?)", text, re.I):
            x, y = float(a.replace(",", ".")), float(b.replace(",", "."))
            if 0 <= x <= y <= maximum and y > 0 and (key.startswith("km_") or (x.is_integer() and y.is_integer())):
                vals.add((x, y))
            else:
                vals.add(None)
        candidates[key] = next(iter(vals))[0] if len(vals) == 1 and None not in vals else None
    if all(v is None for v in candidates.values()):
        result["reason"] = "no_explicit_opening_metrics"
        return result
    # This file never claims that the captured bytes originated at SOURCE;
    # caller-provided file provenance is not authenticated by a SHA-256.
    result["state"] = "DIAGNOSTIC_ONLY"
    result["reason"] = "source_provenance_and_permission_unverified"
    result["report"] = candidates
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    args = cli.parse_args()
    with args.input.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    print(json.dumps(parse(raw), ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
