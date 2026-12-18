#!/usr/bin/env python3
"""Immutable private NEXUS request receipts; not a distributed quota lock."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

from archive_store import make_store

SCHEMA = "nexus-request-receipt/1"
HOSTS = frozenset(("api.open-meteo.com", "ensemble-api.open-meteo.com",
                   "historical-forecast-api.open-meteo.com", "previous-runs-api.open-meteo.com",
                   "single-runs-api.open-meteo.com"))
AGENTS = frozenset(("alp-operate",))
MAX_BYTES = 2 * 1024 * 1024
ID = re.compile(r"[1-9][0-9]{0,19}")


def identity(agent, run_id, attempt):
    if agent not in AGENTS or not all(isinstance(s, str) and ID.fullmatch(s) for s in (run_id, attempt)):
        raise ValueError("invalid run identity")
    return f"nexus/requests/v1/{agent}/{run_id}-{attempt}.json"


def aggregate(log):
    """Project only known host/hour counts; reject inconsistent or malformed rows."""
    if not log.is_file():
        return {}, "UNKNOWN", 0
    with log.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("audit too large")
    buckets = defaultdict(Counter)
    valid = invalid = 0
    for line in raw.splitlines():
        try:
            row = json.loads(line)
            counts = row["hosts"]
            hours = row["hours_utc"]
            if not isinstance(counts, dict) or not isinstance(hours, dict):
                raise ValueError("invalid row")
            parsed = {}
            totals = Counter()
            for hour, values in hours.items():
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}", hour):
                    raise ValueError("invalid hour")
                datetime.strptime(hour, "%Y-%m-%dT%H")
                if not isinstance(values, dict):
                    raise ValueError("invalid bucket")
                for host, n in values.items():
                    if host not in HOSTS or type(n) is not int or not 0 <= n <= 10_000_000:
                        raise ValueError("invalid count")
                parsed[hour] = Counter(values)
                totals.update(values)
            if any(type(n) is not int or n < 0 or h not in HOSTS for h, n in counts.items()) or dict(totals) != counts:
                raise ValueError("inconsistent totals")
            for hour, c in parsed.items():
                buckets[hour].update(c)
            valid += 1
        except (ValueError, KeyError, TypeError, AttributeError):
            invalid += 1
    state = "PARTIAL" if valid and invalid else "MEASURED" if valid and buckets else "UNKNOWN"
    return {h: dict(c) for h, c in sorted(buckets.items())}, state, invalid


def receipt(log, agent, run_id, attempt, commit):
    identity(agent, run_id, attempt)
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("invalid commit")
    hours, state, invalid = aggregate(log)
    return {"schema": SCHEMA, "agent": agent, "run_id": run_id, "attempt": attempt,
            "commit": commit, "state": state, "invalid_rows": invalid,
            "hours_utc": hours, "scope": "instrumented urllib attempts; lower bound",
            "global_budget_verified": False}


def persist(store, log, agent, run_id, attempt, commit):
    path = identity(agent, run_id, attempt)
    obj = receipt(log, agent, run_id, attempt, commit)
    # No generation timestamp: identical input can be retried idempotently.
    raw = (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    if store.stat(path) is None:
        quota = store.quota()
        if not quota or quota.get("libre_bytes") is None or quota["libre_bytes"] < 1_000_000_000:
            raise ValueError("archive quota unknown or insufficient")
    store.put(path, raw)
    if store.get(path) != raw:
        raise ValueError("receipt readback mismatch")
    return {"state": obj["state"], "receipt_sha256": hashlib.sha256(raw).hexdigest(),
            "readback_verified": True, "global_budget_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("local", "gdrive"), required=True)
    parser.add_argument("--dest")
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--agent", choices=sorted(AGENTS), required=True)
    args = parser.parse_args()
    try:
        # Validate before accessing the remote backend.
        run_id = os.environ.get("GITHUB_RUN_ID")
        attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
        commit = os.environ.get("GITHUB_SHA")
        identity(args.agent, run_id, attempt)
        result = persist(make_store(args.backend, args.dest), args.log, args.agent, run_id, attempt, commit)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        # Never echo URLs, session identifiers or remote response bodies.
        print(json.dumps({"state": "UNKNOWN", "error_type": type(exc).__name__}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
