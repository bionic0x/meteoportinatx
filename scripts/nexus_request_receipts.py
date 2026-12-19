#!/usr/bin/env python3
"""Immutable private NEXUS request receipts; not a distributed quota lock."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime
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
AGENTS = frozenset(("alp-operate", "nwp-capture"))
MAX_BYTES = 2 * 1024 * 1024
ID = re.compile(r"[1-9][0-9]{0,19}")


def identity(agent, run_id, attempt):
    if agent not in AGENTS or not all(isinstance(s, str) and ID.fullmatch(s) for s in (run_id, attempt)):
        raise ValueError("invalid run identity")
    return f"nexus/requests/v1/{agent}/{run_id}-{attempt}.json"


def aggregate(log, *, project_hosts=False):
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
                    if (not project_hosts and host not in HOSTS) or type(n) is not int or not 0 <= n <= 10_000_000:
                        raise ValueError("invalid count")
                parsed[hour] = Counter(values)
                totals.update(values)
            if any(type(n) is not int or n < 0 or (not project_hosts and h not in HOSTS) for h, n in counts.items()) or dict(totals) != counts:
                raise ValueError("inconsistent totals")
            for hour, c in parsed.items():
                projected = {h: n for h, n in c.items() if h in HOSTS}
                if projected:
                    buckets[hour].update(projected)
            valid += 1
        except (ValueError, KeyError, TypeError, AttributeError):
            invalid += 1
    state = "PARTIAL" if valid and invalid else "MEASURED" if valid and buckets else "UNKNOWN"
    return {h: dict(c) for h, c in sorted(buckets.items())}, state, invalid


def receipt(log, agent, run_id, attempt, commit):
    identity(agent, run_id, attempt)
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("invalid commit")
    hours, state, invalid = aggregate(log, project_hosts=agent == "nwp-capture")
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


def consolidate(store, identities):
    """Read explicit distinct run-attempt keys; no discovery or writes."""
    keys = sorted(set(identity(*args) for args in identities))
    if not keys or len(keys) > 200:
        raise ValueError("provide 1 to 200 distinct run-attempt keys")
    sums = defaultdict(Counter)
    agents = defaultdict(lambda: {"verified_receipts": 0, "missing_or_invalid": 0,
                                  "measured_receipts": 0, "partial_receipts": 0,
                                  "unknown_receipts": 0, "observed_attempts": 0})
    rows = []
    for path in keys:
        agent = path.split("/")[3]
        status = agents[agent]
        try:
            meta = store.stat(path)
            if not meta or type(meta.get("size")) is not int or not 0 < meta["size"] <= MAX_BYTES:
                raise ValueError("missing or oversized receipt")
            raw = store.get(path)
            if len(raw) != meta["size"] or hashlib.sha256(raw).hexdigest() != meta.get("sha256"):
                raise ValueError("receipt integrity mismatch")
            row = json.loads(raw)
            if (row["schema"] != SCHEMA or identity(row["agent"], row["run_id"], row["attempt"]) != path
                    or not re.fullmatch(r"[a-f0-9]{40}", row["commit"])
                    or row["global_budget_verified"] is not False
                    or row["state"] not in ("MEASURED", "PARTIAL", "UNKNOWN")):
                raise ValueError("receipt identity or schema mismatch")
            hours = row["hours_utc"]
            if not isinstance(hours, dict) or (row["state"] == "UNKNOWN" and hours) or (row["state"] != "UNKNOWN" and not hours):
                raise ValueError("receipt state mismatch")
            for hour, counts in hours.items():
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}", hour):
                    raise ValueError("invalid hour")
                datetime.strptime(hour, "%Y-%m-%dT%H")
                if not isinstance(counts, dict) or any(h not in HOSTS or type(n) is not int or not 0 <= n <= 10**12
                                                       for h, n in counts.items()):
                    raise ValueError("invalid counts")
            # Validate entire receipt before merging any of its counts.
            for hour, counts in hours.items():
                sums[hour].update(counts)
                status["observed_attempts"] += sum(counts.values())
            status["verified_receipts"] += 1
            status[row["state"].lower() + "_receipts"] += 1
            rows.append({"key": path, "state": row["state"], "sha256": meta["sha256"]})
        except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError) as exc:
            status["missing_or_invalid"] += 1
            rows.append({"key": path, "state": "UNKNOWN", "error_type": type(exc).__name__})
    return {"schema": "nexus-request-consolidation/1",
            "requested_receipts": len(keys), "agents": dict(agents),
            "receipts": rows, "hours_utc": {h: dict(c) for h, c in sorted(sums.items())},
            "observed_attempts": sum(sum(c.values()) for c in sums.values()) if sums else None,
            "state": "UNKNOWN" if not sums else "PARTIAL",
            "scope": "explicit receipt selection; observed urllib lower bound; not total quota",
            "global_budget_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("local", "gdrive"), required=True)
    parser.add_argument("--dest")
    parser.add_argument("--log", type=Path)
    parser.add_argument("--agent", choices=sorted(AGENTS))
    parser.add_argument("--receipt", action="append", help="Read-only consolidation: agent:run_id:attempt (repeatable)")
    args = parser.parse_args()
    try:
        if args.receipt:
            if args.log or args.agent:
                raise ValueError("choose consolidation or capture")
            selected = [tuple(x.split(":")) for x in args.receipt]
            for key in selected:
                identity(*key)
            print(json.dumps(consolidate(make_store(args.backend, args.dest), selected), sort_keys=True))
            return 0
        if args.log is None or args.agent is None:
            raise ValueError("capture requires log and agent")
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
