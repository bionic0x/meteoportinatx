"""Opt-in public snapshot acquisition; never imports credentials or private state."""
from __future__ import annotations

import hashlib
import json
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
    if not parsed["core"].get("puntos") or not parsed["core"].get("modelos"):
        raise ValueError("missing mountain forecasts")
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
