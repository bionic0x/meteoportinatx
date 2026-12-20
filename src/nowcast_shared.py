"""Opt-in public snapshot acquisition; never imports credentials or private state."""
from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

PARTS = ("core", "dem", "grid", "series", "extended")
PAGES = "https://bionic0x.github.io/meteoportinatx/pirineo/api/"
RENDER = "https://meteoportinatx-backend-free.onrender.com/v1/pirineo/api/"
MAX_BYTES = 32 * 1024 * 1024
MAX_AGE_HOURS = 6


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(parts):
    doc = {"schema": 1, "parts": {p: sha(raw) for p, raw in sorted(parts.items())}}
    return sha(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())


def read_json(raw):
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("JSON object required")
    return result


def issue_time(issued):
    if not isinstance(issued, str):
        raise ValueError("missing issue")
    dt = datetime.fromisoformat(issued.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("issue needs timezone")
    return dt.astimezone(timezone.utc)


def fresh(issued, now=None):
    try:
        age = ((now or datetime.now(timezone.utc)) - issue_time(issued)).total_seconds()
        return -360 <= age <= MAX_AGE_HOURS * 3600
    except (TypeError, ValueError):
        return False


# Existing producer windows: no cross-model or cross-point completion.
POINT_WINDOWS = {
    "temperature_2m:0-24h": (24, ("tmin24", "tmax24"), False),
    "precipitation:0-24h": (24, ("pr24",), True),
    "precipitation:0-72h": (72, ("pr72",), True),
    "snowfall:0-24h": (24, ("nieve24_cm",), True),
    "snowfall:0-72h": (72, ("nieve72_cm",), True),
    "wind_gusts_10m:0-24h": (24, ("racha24",), True),
}


def mountain_coverage(core):
    """Report support of the existing point-window summaries, not forecast skill."""
    def names(values):
        return {v for v in values if isinstance(v, str) and v} if isinstance(values, list) else set()

    def rows(values):
        return [v for v in values if isinstance(v, dict)] if isinstance(values, list) else []

    def ids(values):
        return names([v.get("id") for v in rows(values)])

    selected = names(core.get("modelos"))
    models = selected | names(core.get("modelos_esperados"))
    points = rows(core.get("puntos"))
    expected = ids(core.get("pois")) or ids(points)
    by_id = {}
    duplicates = set()
    for row in points:
        key = row.get("id")
        if not isinstance(key, str) or key not in expected:
            continue
        if key in by_id:
            duplicates.add(key)
        by_id[key] = row
    report, usable = {}, set()
    for model in sorted(models):
        fields = {}
        pairs = set()
        for window, (hours, keys, nonnegative) in POINT_WINDOWS.items():
            nvalid = ncomplete = nmissing = 0
            complete_ids = set()
            for pid in expected:
                row = by_id.get(pid, {})
                forecasts = row.get("modelos")
                value = forecasts.get(model) if isinstance(forecasts, dict) else None
                if model not in selected or pid in duplicates or not isinstance(value, dict):
                    nmissing += 1
                    continue
                coverage = value.get("coverage")
                support = coverage.get(window) if isinstance(coverage, dict) else None
                if not isinstance(support, dict):
                    nmissing += 1
                    continue
                count = support.get("valid")
                if (type(count) is not int or not 0 <= count <= hours
                        or type(support.get("expected")) is not int or support["expected"] != hours
                        or type(support.get("complete")) is not bool):
                    nmissing += 1
                    continue
                if support["complete"]:
                    numbers = [value.get(k) for k in keys]
                    if (count != hours or not all(type(v) in (float, int) and math.isfinite(v)
                                                  and (not nonnegative or v >= 0) for v in numbers)
                            or (len(numbers) == 2 and numbers[0] > numbers[1])):
                        nmissing += 1
                        continue
                    ncomplete += 1
                    complete_ids.add(pid)
                nvalid += count
            fields[window] = {
                "valid": nvalid, "expected": len(expected) * hours,
                "complete_points": ncomplete, "missing_or_invalid_points": nmissing,
                "state": ("UNKNOWN" if nvalid == 0 else
                          "VALID" if ncomplete == len(expected) else "DEGRADED"),
                "reason": ("MISSING_OR_INVALID_SUPPORT" if nvalid == 0 and nmissing else
                           "ZERO_VALID_SAMPLES" if nvalid == 0 else
                           "INCOMPLETE_SUPPORT" if ncomplete < len(expected) else None),
            }
            if window == "temperature_2m:0-24h":
                pairs = complete_ids
            elif window == "precipitation:0-24h":
                pairs &= complete_ids
        usable.update(pairs)
        any_valid = any(v["valid"] for v in fields.values())
        full = bool(expected) and all(v["state"] == "VALID" for v in fields.values())
        report[model] = {
            "state": "VALID" if full else "DEGRADED" if any_valid else "UNKNOWN",
            "reason": (None if full else "MODEL_NOT_RETURNED" if model not in selected else
                       "NO_VALID_POINT_SUPPORT" if not any_valid else "INCOMPLETE_POINT_SUPPORT"),
            "usable_points": len(pairs), "fields": fields,
        }
    return {
        "schema": "meteo-point-coverage/1", "expected_points": len(expected),
        "usable_points": len(usable), "models": report,
        "state": ("UNKNOWN" if not usable else
                  "VALID" if all(v["state"] == "VALID" for v in report.values()) else "DEGRADED"),
        "reason": None if usable else "NO_COMPLETE_TEMPERATURE_PRECIPITATION_PAIR",
    }


@dataclass(frozen=True)
class Packet:
    source: str
    issued: str
    generation: str
    parts: Mapping[str, bytes]


def make_packet(parts, source, now=None):
    if set(parts) != set(PARTS) or sum(map(len, parts.values())) > 64 * 1024 * 1024:
        raise ValueError("incomplete or oversized packet")
    if any(len(raw) > MAX_BYTES for raw in parts.values()):
        raise ValueError("oversized part")
    parsed = {p: read_json(raw) for p, raw in parts.items()}
    issued = parsed["core"].get("issued")
    if not fresh(issued, now):
        raise ValueError("snapshot stale or future")
    coverage = mountain_coverage(parsed["core"])
    if not coverage["usable_points"]:
        raise ValueError("UNKNOWN: " + coverage["reason"])
    return Packet(source, issued, identity(parts), MappingProxyType(dict(parts)))


def get(url):
    if not url.startswith((PAGES, RENDER)):
        raise ValueError("unapproved origin")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "MeteoPortinatx-shared/1"})
    with urllib.request.urlopen(req, timeout=15) as response:
        if response.geturl() != url:
            raise ValueError("unexpected redirect")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("oversized response")
        return raw, response.headers


def pages(getter=get, now=None):
    raw, _ = getter(PAGES + "snapshot-manifest.json")
    manifest = read_json(raw)
    if manifest.get("schema") != "meteo-public-pirineo/1" or not fresh(manifest.get("issued"), now):
        raise ValueError("invalid or stale Pages manifest")
    hashes = manifest.get("parts")
    if not isinstance(hashes, dict) or set(hashes) != set(PARTS):
        raise ValueError("incomplete Pages manifest")
    parts = {p: getter(PAGES + p + ".json")[0] for p in PARTS}
    if any(sha(raw) != hashes[p] for p, raw in parts.items()):
        raise ValueError("Pages snapshot mismatch")
    packet = make_packet(parts, "shared-pages", now)
    if packet.issued != manifest["issued"]:
        raise ValueError("Pages issue mismatch")
    return packet


def render(getter=get, now=None):
    parts, generations = {}, set()
    for part in PARTS:
        raw, headers = getter(RENDER + part + ".json")
        generation = headers.get("X-Meteo-Snapshot", "")
        if headers.get("X-Meteo-Freshness") != "fresh" or not re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{64}", generation):
            raise ValueError("Render snapshot unavailable or legacy")
        parts[part] = raw
        generations.add(generation)
    packet = make_packet(parts, "shared-render", now)
    expected = issue_time(packet.issued).strftime("%Y%m%dT%H%M%SZ") + "-" + packet.generation
    if generations != {expected}:
        raise ValueError("Render generation mismatch")
    return packet


def acquire(getter=get, now=None):
    """Prefer Pages, where official API credentials already exist in Actions."""
    failures = []
    for source, loader in (("Pages", pages), ("Render", render)):
        try:
            return loader(getter, now), failures
        except (OSError, ValueError, TypeError, KeyError) as exc:
            # No URL, headers, keys or provider payloads enter status.
            failures.append(source + ": " + type(exc).__name__)
    return None, failures


def emit_manifest(folder: Path):
    parts = {p: (folder / (p + ".json")).read_bytes() for p in PARTS}
    packet = make_packet(parts, "shared-pages")
    doc = {"schema": "meteo-public-pirineo/1", "issued": packet.issued,
           "parts": {p: sha(raw) for p, raw in parts.items()}}
    target = folder / "snapshot-manifest.json"
    target.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return target


def probe(getter=get, now=None):
    """Check both remote origins independently; no local export or fallback."""
    now = now or datetime.now(timezone.utc)
    rows = {}
    for name, loader in (("Pages", pages), ("Render", render)):
        try:
            packet = loader(getter, now)
            core = read_json(packet.parts["core"])
            extended = read_json(packet.parts["extended"])
            sources = extended.get("sources")
            rows[name] = {
                "state": "VERIFIED_PACKET",
                "issued": packet.issued,
                "generation": packet.generation,
                "age_seconds": round((now - issue_time(packet.issued)).total_seconds()),
                "parts_verified": len(packet.parts),
                "core_models_present": bool(core.get("modelos")),
                "extended_models_ok": sum(isinstance(v, dict) and v.get("state") == "OK"
                                          for v in sources.values()) if isinstance(sources, dict) else None,
            }
        except urllib.error.HTTPError as exc:
            rows[name] = {"state": "UNKNOWN", "error_type": "HTTPError", "http_status": exc.code}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            # Never include raw provider messages, URLs or response contents.
            rows[name] = {"state": "UNKNOWN", "error_type": type(exc).__name__}
    return {"schema": "meteo-shared-origin-probe/1", "checked_at": now.isoformat(),
            "origins": rows, "both_verified": all(row["state"] == "VERIFIED_PACKET" for row in rows.values()),
            "scientific_skill_verified": False, "local_fallback_used": False}


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Check public Pirineo packet integrity and freshness.")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero unless both origins verify.")
    args = parser.parse_args()
    result = probe()
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(args.strict and not result["both_verified"])


if __name__ == "__main__":
    raise SystemExit(main())
