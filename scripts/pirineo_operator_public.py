#!/usr/bin/env python3
"""Public facts from dated operator declarations, independent of weather/agent reports."""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from alp_reports import URLS, capture

SCHEMA = "ski-operator-daily/1"
TZ = ZoneInfo("Europe/Madrid")
MAX_AGE_H = 6
# Only Masella has a tested parser. FGC's dynamic shell is not parsed.
SUPPORTED = ("masella",)
METRICS = {"pistes_open_declared": (65, True), "km_open_declared": (74, False),
           "lifts_running_declared": (17, True)}


def number(value, limit, integer):
    if (type(value) not in (int, float) or not math.isfinite(value) or
            not 0 <= value <= limit or (integer and value != int(value))):
        return None
    return int(value) if integer else value


def project(domain, raw, now):
    row = {"state": "UNKNOWN", "reason": "unavailable", "source_url": URLS[domain],
           "retrieved_at": None, "report_date": None, "raw_sha256": None,
           **dict.fromkeys(METRICS)}
    if not isinstance(raw, dict):
        return row
    if raw.get("domain") != domain or raw.get("source_url") != URLS[domain]:
        row["reason"] = "source_mismatch"
        return row
    if raw.get("state") != "parsed":
        row["reason"] = {"error": "fetch_error", "not_parsed": "not_parsed",
                         "dated_other_day": "wrong_day"}.get(raw.get("state"), "unavailable")
        return row
    report = raw.get("report")
    if not isinstance(report, dict) or report.get("semantic") != "daily_operator_declaration_not_live":
        row["reason"] = "invalid_semantics"
        return row
    try:
        stamp = datetime.fromisoformat(raw["retrieved_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError("naive time")
        age = (now - stamp).total_seconds() / 3600
        if not 0 <= age <= MAX_AGE_H:
            raise ValueError("capture expired")
    except (ValueError, KeyError, TypeError, AttributeError):
        row["reason"] = "invalid_capture_time"
        return row
    if report.get("report_date") != now.astimezone(TZ).date().isoformat():
        row["reason"] = "wrong_day"
        return row
    digest = raw.get("raw_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        row["reason"] = "missing_evidence_hash"
        return row
    values = {k: number(report.get(k), *rules) for k, rules in METRICS.items()}
    row.update(retrieved_at=stamp.isoformat(), report_date=report["report_date"], raw_sha256=digest)
    if not any(v is not None for v in values.values()):
        row["reason"] = "no_metrics"
        return row
    row.update(values, state="DECLARED_DAILY", reason=None)
    return row


def build(approved, fetch=capture, clock=lambda: datetime.now(timezone.utc)):
    records = {}
    # Do not query or redistribute any operator without explicit public approval.
    with tempfile.TemporaryDirectory(prefix="ski-operator-") as tmp:
        for domain in URLS:
            if domain not in SUPPORTED:
                records[domain] = {"state": "UNKNOWN", "reason": "parser_not_available", "source_url": URLS[domain]}
            elif domain not in approved:
                records[domain] = {"state": "UNKNOWN", "reason": "public_permission_not_configured", "source_url": URLS[domain]}
            else:
                try:
                    raw = fetch(domain, Path(tmp))
                    records[domain] = project(domain, raw, clock())
                except (OSError, ValueError, TypeError, KeyError):
                    records[domain] = {"state": "UNKNOWN", "reason": "fetch_error", "source_url": URLS[domain]}
    return {"schema": SCHEMA, "generated_at": clock().isoformat(),
            "semantic": "daily_operator_declaration_not_live", "records": records}


def stage(api, approved, **kwargs):
    path = api / "core.json"
    core = json.loads(path.read_bytes())
    # Fixed allowlist projection only. Never copy raw HTML, private paths or free text.
    result = build(approved, **kwargs)
    core["ski_operator_daily"] = result
    fd, name = tempfile.mkstemp(prefix=".operator-", dir=api)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(core, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--api", type=Path, required=True)
    args = p.parse_args()
    approved = set(os.environ.get("ALP_OPERATOR_PUBLIC", "").split(","))
    result = stage(args.api, approved)
    print(json.dumps({domain: row["state"] for domain, row in result["records"].items()}))


if __name__ == "__main__":
    main()
