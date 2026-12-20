#!/usr/bin/env python3
"""Read-only public Render API contract: bounded diagnostics, no provider acquisition."""
import argparse
import json
import os
import urllib.request
from urllib.error import URLError

from check_backend_parity import DEFAULT_BACKEND, compare, compare_commit, last_backend_change, expected_version

ORIGIN = "https://bionic0x.github.io"
REQUIRED = {"x-meteo-freshness", "x-meteo-snapshot"}
MAX_BYTES = 1024 * 1024


def get(path):
    req = urllib.request.Request((os.environ.get("METEO_BACKEND_URL") or DEFAULT_BACKEND).rstrip("/") + path, headers={
        "Origin": ORIGIN, "User-Agent": "meteoportinatx-public-contract"})
    with urllib.request.urlopen(req, timeout=60) as res:
        body = res.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("oversized public response")
        doc = json.loads(body)
        if not isinstance(doc, dict):
            raise ValueError("invalid public JSON")
        return doc, dict(res.headers.items())


def cors_ok(headers):
    h = {k.lower(): v for k, v in headers.items()}
    expose = {v.strip().lower() for v in h.get("access-control-expose-headers", "").split(",")}
    return h.get("access-control-allow-origin") == ORIGIN and REQUIRED <= expose


def status_summary(doc, expected):
    domains = doc.get("domains")
    if not isinstance(domains, dict):
        domains = {}
    states = {}
    valid = True
    for key in ("portinatx", "pirineo"):
        row = domains.get(key)
        state = row.get("data_state") if isinstance(row, dict) else None
        known = state in ("FRESH", "STALE", "UNKNOWN")
        valid = valid and known
        states[key] = state if known else "UNKNOWN"
    return {"version_ok": doc.get("version") == expected,
            "states_valid": valid,
            "domains_present": set(states) <= set(domains),
            "data_states": states,
            "both_fresh": all(v == "FRESH" for v in states.values()),
            "durable_state": doc.get("durable_state") is True}


def probe(getter=get, *, ref="HEAD"):
    try:
        expected = expected_version(ref=ref)
        health, _ = getter("/healthz")
        version_ok, _ = compare(health, expected)
        commit_ok, _ = compare_commit(health, last_backend_change(ref=ref))
        status, headers = getter("/v1/status")
        summary = status_summary(status, expected)
        result = {"schema": "backend-public-contract/1", "health_ok": health.get("status") == "ok",
                  "version_ok": version_ok, "commit_ok": commit_ok, "cors_ok": cors_ok(headers),
                  "status": summary}
        result["contract_ok"] = all(result[k] for k in ("health_ok", "version_ok", "commit_ok", "cors_ok")) and summary["version_ok"] and summary["domains_present"] and summary["states_valid"]
        return result
    except (URLError, OSError, ValueError, TypeError, KeyError) as exc:
        return {"schema": "backend-public-contract/1", "contract_ok": False, "error_type": type(exc).__name__}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD")
    args = parser.parse_args()
    result = probe(ref=args.ref)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if result["contract_ok"] else 1)
