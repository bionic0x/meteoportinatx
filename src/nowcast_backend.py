#!/usr/bin/env python3
"""Persistent, read-only public API + two meteorological collectors.

One process, one durable volume, stdlib only. The legacy engines and their
private forensic histories remain untouched; only explicitly projected JSON
is ever served. No public refresh endpoint exists.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import nowcast
import nowcast_shared
import pirineo_meta
from portus_policy import require_public_safe

from meteo_version import PRODUCT_VERSION as VERSION  # noqa: E402  (fuente única: src/meteo_version.py)
DOMAINS = nowcast.DOMAINS
PARTS = nowcast.PARTS
DEFAULT_INTERVALS = {"portinatx": 300, "pirineo": 10800}
AGE_HOURS = {"portinatx": 1, "pirineo": 6}
UTC = timezone.utc
CORS_ORIGINS = frozenset(("https://bionic0x.github.io", "http://localhost:8789", "http://127.0.0.1:8789"))
SAFE_DOMAIN = re.compile(r"^(portinatx|pirineo)$")
SAFE_PART = re.compile(r"^[a-z][a-z0-9_]{0,35}$")
# Contract of `portinatx_degen.local_hazard_state` / `build_app`.
# Output a missing provider as UNKNOWN; never drop a rain signal or infer calm.
PUBLIC_HAZARD_CHANNELS = (
    "lluvia_pluviometros", "lluvia_metar_aemet", "radar", "rayos",
    "viento", "mar", "frente_racha", "runoff", "flooding",
)
PUBLIC_LEVELS = frozenset(("quiet", "watch", "alert", "alarm", "unknown", "—"))
PUBLIC_WARNING_KINDS = frozenset(("INICIAL", "ESCALADA", "DESCENSO"))
PUBLIC_BIAS_NUMBERS = frozenset((
    "n", "n_detect_mismatch", "n_marshall_palmer", "n_tropical",
    "ratio_marshall_palmer", "ratio_tropical",
))


def iso_utc(dt=None):
    return (dt or datetime.now(UTC)).astimezone(UTC).isoformat()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".part-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _utc_issue(stamp):
    if not isinstance(stamp, str):
        raise ValueError("issued timestamp missing")
    dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("issued timestamp is timezone-naive")
    dt = dt.astimezone(UTC)
    if not (-300 <= (datetime.now(UTC) - dt).total_seconds() <= 3600):
        raise ValueError("issued timestamp outside a valid collection window")
    return dt


def _pick(data, keys):
    """Explicit, deny-by-default projection; new schema keys stay private."""
    return {key: data[key] for key in keys if isinstance(data, dict) and key in data}


def _public_hazard(original):
    """Project every engine-emitted local hazard, including absent/unknown rain."""
    hazard = original if isinstance(original, dict) else {}
    result = {}
    for key in PUBLIC_HAZARD_CHANNELS:
        if key in ("runoff", "flooding"):
            # These are owner-entered/manual observations, never public evidence.
            result[key] = {"estado": "UNKNOWN", "nivel": "unknown"}
            continue
        value = hazard.get(key)
        if not isinstance(value, dict):
            result[key] = {"estado": "UNKNOWN", "nivel": "unknown"}
            continue
        state = value.get("estado")
        level = value.get("nivel")
        if state not in ("OBSERVED", "UNKNOWN") or level not in PUBLIC_LEVELS:
            result[key] = {"estado": "UNKNOWN", "nivel": "unknown"}
            continue
        result[key] = {"estado": state, "nivel": level if state == "OBSERVED" else "unknown"}
        if state == "OBSERVED" and isinstance(value.get("local"), bool):
            result[key]["local"] = value["local"]
    return result


def _public_warning_changes(original, official):
    """Only structured warning transitions and CAP/MeteoAlarm-matched events."""
    if not isinstance(official, dict) or official.get("verificado") is not True:
        return []
    institutional = {
        (w.get("nivel"), w.get("tipo"), w.get("evento"), w.get("desde"), w.get("hasta"))
        for w in (official.get("all") or []) if isinstance(w, dict)
    }
    result = []
    for change in original if isinstance(original, list) else []:
        if not isinstance(change, dict):
            continue
        kind = change.get("kind")
        if kind == "NUEVO":
            signature = tuple(change.get(k) for k in ("nivel", "tipo", "evento", "onset", "expires"))
            if signature in institutional:
                result.append(_pick(change, {"kind", "nivel", "tipo", "evento", "onset", "expires", "posible"}))
        elif kind in PUBLIC_WARNING_KINDS:
            if change.get("de") in PUBLIC_LEVELS and change.get("a") in PUBLIC_LEVELS:
                result.append(_pick(change, {"kind", "de", "a"}))
    return result


def _public_bias(original):
    """No station IDs, owner notes, arbitrary flags or free-text metadata."""
    if not isinstance(original, dict):
        return {}
    return {k: v for k in PUBLIC_BIAS_NUMBERS
            if (v := original.get(k)) is not None and isinstance(v, (int, float))
            and not isinstance(v, bool) and math.isfinite(v) and v >= 0}


def _public_sea_pairing(original):
    """#8: model/buoy pairing for `mar_boyas`. Fixed states, configured buoys,
    timezone-aware ISO times and finite numbers only; otherwise absent (UNKNOWN)."""
    if not isinstance(original, dict) or original.get("estado") not in ("PAIRED", "NO_COMPARABLE"):
        return None
    if original["estado"] == "NO_COMPARABLE":
        return {"estado": "NO_COMPARABLE", "pares": []}
    buoys = set(nowcast.coastal.CFG["portus_buoys"].values())
    pairs = []
    for p in original.get("pares") if isinstance(original.get("pares"), list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("boya"), str) or p["boya"] not in buoys \
                or not isinstance(p.get("t"), str):
            continue
        try:
            if len(p["t"]) > 40 or datetime.fromisoformat(p["t"].replace("Z", "+00:00")).tzinfo is None:
                continue
        except ValueError:
            continue
        nums = [p.get("obs_hs"), p.get("mod_hs")]
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in nums):
            pairs.append({"boya": p["boya"], "t": p["t"], "obs_hs": round(nums[0], 2), "mod_hs": round(nums[1], 2)})
    # PAIRED without a single valid pair cannot be shown as PAIRED: leave it absent (UNKNOWN).
    return {"estado": "PAIRED", "pares": pairs[:len(buoys)]} if pairs else None


def _public_view(domain: str, part: str, original: dict) -> dict:
    """Public schema projection. Never copy an incoming core mapping wholesale.

    Private testimony, overrides, notes, and future unreviewed fields are denied
    by default, including nested fields in warnings, governance and channels.
    """
    if domain == "portinatx" and part == "core":
        gov = original.get("governance") or {}
        official = original.get("official") or {}
        precaution = original.get("precaution") or {}
        site = original.get("site") or {}
        now = original.get("nowcast") or {}
        outlook = original.get("outlook") or {}
        allowed = {"cycle_id", "issued", "engine", "portus_policy"}
        result = _pick(original, allowed)
        result["site"] = _pick(site, {"name", "lat", "lon"})
        result["official"] = _pick(official, {"level_now", "level_36h", "verificado", "source", "status",
                                              "fuente_oficial", "fuente_oficial_nota"})
        # CAP/MeteoAlarm institutional event fields; no arbitrary provider fields.
        result["official"]["all"] = [
            _pick(w, {"nivel", "rank", "tipo", "evento", "desde", "hasta", "activo", "umbral", "posible", "vigencia",
                      "caduca_prudente", "emitido", "area"})
            for w in official.get("all", []) if isinstance(w, dict)
        ]
        result["warning_changes"] = _public_warning_changes(original.get("warning_changes"), official)
        result["hazard"] = _public_hazard(original.get("hazard"))
        result["precaution"] = {**_pick(precaution, {"level", "transition", "insufficient", "rain_coverage"}),
                                "decision": {}, "exit_conditions": []}
        result["nowcast"] = _pick(now, {"level", "proposed", "transition", "insufficient", "rain_coverage"})
        result["outlook"] = {**_pick(outlook, {"level", "proposed", "transition"}), "reasons": []}
        coverage = original.get("coverage")
        result["coverage"] = coverage if isinstance(coverage, (int, float)) and not isinstance(coverage, bool) else None
        result["governance"] = {
            "claims": [], "claims_count": {}, "predictions": [],
            "predictions_summary": {}, "anomalies": [], "dissent": [], "overrides": {},
            "bias": _public_bias(gov.get("bias")),
            "episode": _pick(gov.get("episode") or {}, {"phase"}),
        }
        result["channels"] = [
            {**_pick(c, {"name", "level", "kind", "confidence", "available", "local", "data_time", "age_min"}),
             "evidence": [],
             **({"pareo_modelo": pm} if c.get("name") == "mar_boyas"
                and (pm := _public_sea_pairing(c.get("pareo_modelo"))) else {})}
            for c in (original.get("channels") or []) if isinstance(c, dict)
        ]
        result["sources"] = [
            {**_pick(src, {"name", "status", "data_time", "freshness", "age_min", "limit_min"}),
             # Only predefined metric families and finite state labels may be public.
             "metrics_freshness": {k: v for k, v in (src.get("metrics_freshness") or {}).items()
                                   if k in ("wave", "wind", "sea_level")
                                   and v in ("FRESH", "STALE", "UNKNOWN")},
             "detail": ""}
            for src in (original.get("sources") or []) if isinstance(src, dict)
        ]
        result["history"] = [
            _pick(item, {"id", "level", "nowcast"})
            for item in (original.get("history") or []) if isinstance(item, dict)
        ]
        return result
    if domain == "portinatx" and part == "forense":
        # Retain structured diagnostics only. No owner narratives by default.
        return _pick(original, {"status", "corregido", "modelos", "info", "aprendizaje", "puntuacion", "dias", "nucleo", "desfase", "oleaje", "pares_cols", "n_dias", "portus_policy"})
    # Other arrays come from dedicated producer schemas, not owner-authored core.
    return original


class Store:
    """SQLite audit/chain plus immutable, atomic public projection snapshots."""
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.public = self.root / "public"
        self.public.mkdir(exist_ok=True)
        self.db = self.root / "forensics.sqlite3"
        self._write_lock = threading.RLock()
        self._init_db()

    def _connect(self):
        c = sqlite3.connect(self.db, timeout=30)
        c.execute("PRAGMA busy_timeout=30000")
        return c

    @contextmanager
    def _db(self):
        db = self._connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def _init_db(self):
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS cycles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL CHECK(domain IN ('portinatx','pirineo')),
                issued TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                previous_chain TEXT NOT NULL,
                chain_sha256 TEXT NOT NULL,
                source_count INTEGER NOT NULL,
                status TEXT NOT NULL,
                UNIQUE(domain, issued)
            );
            CREATE TABLE IF NOT EXISTS failures (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                reason TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS cycles_domain_time ON cycles(domain,id DESC);
            """)

    def failure(self, domain, reason):
        with self._db() as db:
            db.execute("INSERT INTO failures(domain,recorded_at,reason) VALUES(?,?,?)",
                       (domain, iso_utc(), str(reason)[:120]))

    def publish(self, domain: str, app_path: Path):
        if domain not in DOMAINS:
            raise ValueError("unknown domain")
        app_path = Path(app_path)
        parsed = {}
        for part in PARTS[domain]:
            file = app_path / f"{part}.json"
            payload = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError(f"invalid JSON object: {part}")
            if domain == "portinatx":
                require_public_safe(part, payload)
            parsed[part] = payload
        issued = parsed["core"].get("issued")
        _utc_issue(issued)
        if domain == "portinatx":
            # kind=context (sidecar climatológico) es contexto, no una fuente costera utilizable: no puede
            # sostener la publicación cuando todas las fuentes reales han fallado.
            usable = sum(x.get("status") == "ok" and x.get("kind") != "context"
                         for x in parsed["core"].get("sources", []) if isinstance(x, dict))
            if not usable:
                raise ValueError("no fresh, usable coastal source")
        else:
            coverage = nowcast_shared.mountain_coverage(parsed["core"])
            usable = coverage["usable_points"]
            if not usable:
                raise ValueError("UNKNOWN: " + coverage["reason"])
        projected = {part: json.dumps(_public_view(domain, part, parsed[part]), ensure_ascii=False,
                                      sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
                     for part in PARTS[domain]}
        # Identity covers every public part, independent of dictionary insertion order.
        manifest = {"schema": 1, "parts": {p: _sha(raw) for p, raw in sorted(projected.items())}}
        manifest_raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
        package_hash = _sha(manifest_raw)
        with self._write_lock:
            domain_root = self.public / domain
            domain_root.mkdir(exist_ok=True)
            version = _utc_issue(issued).strftime("%Y%m%dT%H%M%SZ") + "-" + package_hash
            destination = domain_root / version
            # Reject changed content under an existing issue. No silent revisions.
            # Legacy core-only hashes remain readable; republishing them requires
            # a new issue because full-package identity was not recorded then.
            with self._db() as db:
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute("SELECT sha256 FROM cycles WHERE domain=? AND issued=?",
                                      (domain, issued)).fetchone()
                if existing and existing[0] != package_hash:
                    raise ValueError("conflicting content for existing issued; use a new emission")
                if destination.exists():
                    if any((destination / (p + ".json")).read_bytes() != raw
                           for p, raw in projected.items()):
                        raise ValueError("published generation integrity mismatch")
                    if (destination / "manifest.json").read_bytes() != manifest_raw:
                        raise ValueError("published manifest integrity mismatch")
                else:
                    tmp = Path(tempfile.mkdtemp(prefix=".staging-", dir=domain_root))
                    try:
                        for name, raw in projected.items():
                            (tmp / f"{name}.json").write_bytes(raw)
                        (tmp / "manifest.json").write_bytes(manifest_raw)
                        tmp.replace(destination)
                    finally:
                        if tmp.exists():
                            shutil.rmtree(tmp)
                if domain == "pirineo":
                    payload = {p: parsed[p] for p in ("core", "series", "extended")}
                    raw = gzip.compress(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode(), mtime=0)
                    _write_atomic(self.root / "private_history" / domain / (version + "-" + _sha(raw) + ".json.gz"), raw)
                if not existing:
                    prev = db.execute("SELECT chain_sha256 FROM cycles WHERE domain=? ORDER BY id DESC LIMIT 1", (domain,)).fetchone()
                    chain_prev = prev[0] if prev else "0" * 64
                    chain = _sha((chain_prev + "\n" + domain + "\n" + issued + "\n" + package_hash).encode())
                    db.execute("INSERT INTO cycles(domain,issued,recorded_at,sha256,previous_chain,chain_sha256,source_count,status) "
                               "VALUES(?,?,?,?,?,?,?,?)", (domain,issued,iso_utc(),package_hash,chain_prev,chain,usable,"PUBLISHED"))
            # Commit index before switching readers. If pointer write fails, the
            # previous snapshot remains valid; retrying the identical cycle repairs
            # the pointer without duplicating the audit chain.
            _write_atomic(domain_root / "CURRENT.json", json.dumps(
                {"version":version,"issued":issued,"sha256":package_hash,"hash_scope":"public-package-v1"},
                separators=(",", ":")).encode())
            versions = sorted((p for p in domain_root.iterdir() if p.is_dir() and not p.name.startswith(".")), reverse=True)
            keep = {destination, *versions[:12]}
            for stale in versions:
                if stale not in keep:
                    shutil.rmtree(stale)
        return {"domain": domain, "issued": issued, "sha256": package_hash, "source_count": usable}

    def read_public(self, domain: str, part: str):
        if domain not in DOMAINS or part not in PARTS[domain] or not SAFE_PART.fullmatch(part):
            raise KeyError("invalid domain or part")
        pointer = json.loads((self.public / domain / "CURRENT.json").read_text())
        version = pointer["version"]
        if not re.fullmatch(r"\d{8}T\d{6}Z-(?:[a-f0-9]{12}|[a-f0-9]{64})", version):
            raise ValueError("invalid snapshot reference")
        raw = (self.public / domain / version / (part + ".json")).read_bytes()
        if domain == "portinatx":
            # Never serve a snapshot created before the P0 hold, even if it is
            # still CURRENT on a persistent disk. Do not rewrite the ledger.
            require_public_safe(part, json.loads(raw))
        age = (datetime.now(UTC) - datetime.fromisoformat(pointer["issued"].replace("Z", "+00:00"))).total_seconds() / 3600
        return raw, ("fresh" if -0.1 <= age <= AGE_HOURS[domain] else "stale"), pointer

    def verify_chain(self):
        """Detect accidental index inconsistencies (NOT an independent signature).

        Everything being verified remains on the same potentially ephemeral disk.
        A malicious operator with DB write access can recompute every row.
        """
        errors = []
        counts = {d: 0 for d in DOMAINS}
        previous = {d: "0" * 64 for d in DOMAINS}
        last = {}
        with self._db() as db:
            rows = db.execute("SELECT domain,issued,sha256,previous_chain,chain_sha256 FROM cycles ORDER BY id").fetchall()
        for domain, issued, core_hash, previous_hash, chain_hash in rows:
            counts[domain] += 1
            expected = _sha((previous[domain] + "\n" + domain + "\n" + issued + "\n" + core_hash).encode())
            if previous_hash != previous[domain] or chain_hash != expected:
                errors.append(f"{domain}: chain mismatch at index {counts[domain]}")
            previous[domain] = chain_hash
            last[domain] = (issued, core_hash)
        for domain, (issued, core_hash) in last.items():
            try:
                raw, _, pointer = self.read_public(domain, "core")
                actual = _sha(raw)
                if pointer.get("hash_scope") == "public-package-v1":
                    folder = self.public / domain / pointer["version"]
                    manifest_raw = (folder / "manifest.json").read_bytes()
                    manifest = json.loads(manifest_raw)
                    if set(manifest["parts"]) != set(PARTS[domain]) or any(
                        _sha((folder / (part + ".json")).read_bytes()) != digest
                        for part,digest in manifest["parts"].items()):
                        errors.append(f"{domain}: published part differs from manifest")
                    actual = _sha(manifest_raw)
                if (pointer["issued"] != issued or pointer["sha256"] != core_hash or
                        actual != core_hash):
                    errors.append(f"{domain}: latest snapshot/core differs from index")
            except (OSError, ValueError, KeyError):
                errors.append(f"{domain}: latest snapshot missing or invalid")
        return {"ok": not errors, "cycles_checked": sum(counts.values()),
                "by_domain": counts, "issues": errors,
                "tamper_evident": False, "durable_storage": os.environ.get("NOWCAST_REQUIRE_DISK") == "1"}

    def summary(self, domain: str | None = None):
        with self._db() as db:
            if domain:
                rows = db.execute("SELECT domain,issued,sha256,chain_sha256,source_count FROM cycles WHERE domain=? ORDER BY id DESC LIMIT 24", (domain,)).fetchall()
                counts = db.execute("SELECT COUNT(*) FROM failures WHERE domain=?",(domain,)).fetchone()[0]
            else:
                rows = db.execute("SELECT domain,issued,sha256,chain_sha256,source_count FROM cycles ORDER BY id DESC LIMIT 24").fetchall()
                counts = db.execute("SELECT COUNT(*) FROM failures").fetchone()[0]
        return {"schema":1,"cycle_count_in_window":len(rows),"failures_total":counts,
                "cycles":[{"domain":x[0],"issued":x[1],"sha256":x[2],"chain_sha256":x[3],"source_count":x[4]} for x in rows],
                "note":"Metadata only; no archived measurements, manual interventions or private evidence are exposed"}


class Service:
    def __init__(self, root: Path, *, runner=None, intervals=None):
        self.store = Store(root)
        self.runner = runner or self._runner
        self.intervals = {**DEFAULT_INTERVALS, **(intervals or {})}
        self.state = {d:{"running":False,"last_error":None,"last_success":None,"last_attempt":None} for d in DOMAINS}
        self.lock = threading.RLock()
        self.stop = threading.Event()

    def _runner(self, domain):
        cmd = [sys.executable,"-u",str(Path(__file__).with_name("nowcast.py")),"export","--domain",domain]
        timeout = 245 if domain == "portinatx" else 1800
        env = os.environ.copy()
        if sys.platform == "linux" and env.get("NOWCAST_SERIAL_COLLECTORS") == "1" and env.get("NOWCAST_REQUIRE_DISK") != "1":
            env.update(NOWCAST_FREE_CHILD="1", MALLOC_ARENA_MAX="2")
        result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                timeout=timeout, check=False, env=env)
        # Never forward provider messages, URLs or credentials to service logs.
        for value in re.findall(rb"^collector_peak_kib=(\d{1,10})$", result.stderr or b"", re.M):
            print(f"collector {domain} peak_kib={int(value)} exit={result.returncode}", file=sys.stderr, flush=True)
        if result.returncode != 0:
            raise RuntimeError(f"collector_exit_{result.returncode}")
        return Path(os.environ["PORTINATX_HOME"] if domain=="portinatx" else os.environ["PIRINEO_HOME"]) / "app"

    @staticmethod
    def _preview_enabled():
        return (os.environ.get("PIRINEO_PREVIEW_PAGES") == "1"
                and os.environ.get("NOWCAST_REQUIRE_DISK") == "0"
                and not os.environ.get("METEO_LEDGER"))

    def _pages_preview(self, *, bootstrap=False):
        """Use one verified public generation, never individual replacement models."""
        if not self._preview_enabled():
            return None
        try:
            packet = nowcast_shared.pages()
            issued = _utc_issue(packet.issued)
            extended = nowcast_shared.read_json(packet.parts["extended"])
            _utc_issue(extended.get("issued_utc"))
            sources = extended.get("sources")
            expected = set(pirineo_meta.ENSEMBLES) | set(pirineo_meta.DETERMINISTIC)
            if (extended.get("version") != VERSION or not isinstance(sources, dict)
                    or not extended.get("stations")
                    or not all(isinstance(sources.get(k), dict) for k in expected)):
                return None
            missing = {k for k in expected if sources[k].get("state") != "OK"}
            if missing:
                # A verified quota-limited packet may fill an empty preview only.
                # Preserve all UNKNOWN flags and still schedule the normal refresh.
                if (not bootstrap or not missing.issubset(pirineo_meta.DETERMINISTIC)
                        or (self.store.public / "pirineo" / "CURRENT.json").exists()
                        or not all(sources[k].get("state") == "UNKNOWN"
                                   and sources[k].get("reason") in ("RATE_LIMITED", "QUOTA_BACKOFF")
                                   for k in missing)):
                    return None
            if len(missing) < len(pirineo_meta.DETERMINISTIC) and not extended.get("deterministic"):
                return None
            try:
                _, _, current = self.store.read_public("pirineo", "core")
            except FileNotFoundError:
                pass
            else:
                if missing:
                    return None
                current_issued = nowcast_shared.issue_time(current["issued"])
                if current_issued > issued:
                    return None
                if current_issued == issued:
                    # Compare the canonical public projection, not the upstream
                    # serialization. Reuse an identical fresh complete generation
                    # without refreshing its issuance or writing the local ledger.
                    projected = {
                        part: json.dumps(_public_view("pirineo", part, nowcast_shared.read_json(packet.parts[part])),
                                         ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                         allow_nan=False).encode("utf-8")
                        for part in PARTS["pirineo"]
                    }
                    manifest = {"schema": 1, "parts": {p: _sha(raw) for p, raw in sorted(projected.items())}}
                    manifest_raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
                    package_hash = _sha(manifest_raw)
                    version = issued.strftime("%Y%m%dT%H%M%SZ") + "-" + package_hash
                    if (current.get("hash_scope") != "public-package-v1"
                            or current.get("sha256") != package_hash or current.get("version") != version
                            or current.get("issued") != packet.issued):
                        return None
                    for part, expected_raw in projected.items():
                        raw, freshness, pointer = self.store.read_public("pirineo", part)
                        if freshness != "fresh" or pointer != current or raw != expected_raw:
                            return None
                    stored_manifest = self.store.public / "pirineo" / version / "manifest.json"
                    if stored_manifest.read_bytes() != manifest_raw:
                        return None
                    return {"domain": "pirineo", "issued": current["issued"],
                            "sha256": package_hash, "source_count": nowcast_shared.mountain_coverage(
                                nowcast_shared.read_json(packet.parts["core"]))["usable_points"],
                            "reused": True}
            # Keep the native collector's cache, quota state and ledger untouched.
            with tempfile.TemporaryDirectory() as folder:
                for part in PARTS["pirineo"]:
                    (Path(folder) / (part + ".json")).write_bytes(packet.parts[part])
                result = self.store.publish("pirineo", Path(folder))
        except (HTTPException, OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
            print("pirineo Pages unavailable:", type(exc).__name__, file=sys.stderr, flush=True)
            return None
        if missing:
            result["provisional"] = True
        print("pirineo shared-pages provisional" if missing else "pirineo shared-pages verified", result["issued"], file=sys.stderr, flush=True)
        return result

    def collect_once(self, domain, *, preview_only=False):
        if domain not in DOMAINS:
            raise ValueError("unknown domain")
        with self.lock:
            if self.state[domain]["running"]:
                raise RuntimeError("collection already running")
            self.state[domain]["running"] = True
            self.state[domain]["last_attempt"] = iso_utc()
        try:
            published = self._pages_preview(bootstrap=preview_only) if domain == "pirineo" else None
            origin = "shared-pages" if published is not None else "local"
            if published and published.get("provisional"):
                origin = "shared-pages-partial"
            if published is None:
                if preview_only:
                    return None
                app = self.runner(domain)
                published = self.store.publish(domain, app)
            with self.lock:
                self.state[domain]["last_success"] = published["issued"]
                if published.get("reused") and self.state[domain].get("data_source"):
                    origin = self.state[domain]["data_source"]
                self.state[domain]["data_source"] = origin
                self.state[domain]["last_error"] = None
            return published
        except Exception as exc:
            # API exposes only class, never exception text (URLs may carry keys).
            kind = type(exc).__name__
            self.store.failure(domain,kind)
            with self.lock:
                self.state[domain]["last_error"] = kind
            raise
        finally:
            with self.lock:
                self.state[domain]["running"] = False

    def loop(self, domain):
        while not self.stop.is_set():
            began = time.monotonic()
            try:
                self.collect_once(domain)
            except Exception as exc:
                print(f"collector {domain}: {type(exc).__name__}",file=sys.stderr,flush=True)
            # Start-to-start cadence, without overlap; long cycles catch up
            # only after a short backoff to prevent provider hammering.
            self.stop.wait(max(10, self.intervals[domain] - (time.monotonic() - began)))

    def serial_loop(self, clock=time.monotonic):
        """One collector subprocess at a time; oldest due domain first.
        Preserve both domains, their freshness gates and independent intervals.
        A long cycle can delay the other domain; missed periods are not replayed.
        """
        due = {d: clock() for d in DOMAINS}
        # On cold starts only a public snapshot may overlap the coastal process.
        # Neither the local mountain export nor a second writer may race it.
        warm = None
        if self._preview_enabled() and not (self.store.public / "pirineo" / "CURRENT.json").exists():
            def warm_preview():
                try:
                    self.collect_once("pirineo", preview_only=True)
                except Exception as exc:
                    print("preview startup:", type(exc).__name__, file=sys.stderr, flush=True)

            warm = threading.Thread(target=warm_preview, daemon=True, name="pages-startup")
            warm.start()
        while not self.stop.is_set():
            domain = min(DOMAINS, key=due.__getitem__)
            if domain == "pirineo" and warm is not None:
                warm.join()
                warm = None
                if self.state[domain].get("data_source") == "shared-pages":
                    due[domain] += self.intervals[domain]
                    continue
            delay = max(0, due[domain] - clock())
            if self.stop.wait(delay):
                break
            began = clock()
            try:
                self.collect_once(domain)
            except Exception as exc:
                print(f"collector {domain}: {type(exc).__name__}", file=sys.stderr, flush=True)
            due[domain] = max(began + self.intervals[domain], clock() + 10)

    def start(self):
        if os.environ.get("NOWCAST_SERIAL_COLLECTORS") == "1":
            threading.Thread(target=self.serial_loop, daemon=True, name="collector-serial").start()
            return
        for d in DOMAINS:
            threading.Thread(target=self.loop,args=(d,),daemon=True,name="collector-"+d).start()

    def status(self):
        with self.lock:
            states = json.loads(json.dumps(self.state))
        for d in DOMAINS:
            try:
                _, freshness, ptr = self.store.read_public(d, "core")
                states[d].update({"data_state":freshness.upper(),"issued":ptr["issued"],"sha256":ptr["sha256"],
                                  "interval_seconds":self.intervals[d]})
            except (OSError,ValueError,KeyError):
                states[d].update({"data_state":"UNKNOWN","issued":None,
                                  "interval_seconds":self.intervals[d]})
        return {"version":VERSION,"mode":("persistent-backend" if os.environ.get("NOWCAST_REQUIRE_DISK") == "1" else "ephemeral-preview"),"durable_state":os.environ.get("NOWCAST_REQUIRE_DISK") == "1","domains":states}


def health():
    """#18: sonda de vida con la versión y el commit desplegado (Render define RENDER_GIT_COMMIT).

    Sin variable o con un valor que no sea un hash git, `commit` es None: nunca se inventa.
    No expone ninguna otra variable de entorno."""
    commit = os.environ.get("RENDER_GIT_COMMIT", "").strip().lower()
    return {"status":"ok","version":VERSION,
            "commit":(commit if re.fullmatch(r"[0-9a-f]{7,40}", commit) else None),
            "storage":("persistent" if os.environ.get("NOWCAST_REQUIRE_DISK") == "1" else "ephemeral")}


def handler(service: Service, allowed_origins=CORS_ORIGINS):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log raw request query strings or user IPs.
            pass

        def _send(self, code, data, mime="application/json; charset=utf-8", freshness=None, snapshot=None):
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            if code == 503:
                self.send_header("Retry-After", "10")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Referrer-Policy","no-referrer")
            origin = self.headers.get("Origin")
            if origin in allowed_origins:
                self.send_header("Access-Control-Allow-Origin",origin)
                self.send_header("Access-Control-Expose-Headers","X-Meteo-Freshness, X-Meteo-Snapshot")
                self.send_header("Vary","Origin")
            if freshness:
                self.send_header("X-Meteo-Freshness",freshness)
            if snapshot:
                self.send_header("X-Meteo-Snapshot",snapshot)
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code, obj, **kwargs):
            self._send(code,json.dumps(obj,ensure_ascii=False,separators=(",", ":")).encode(),**kwargs)

        def do_GET(self):
            path=urlsplit(self.path).path
            if path=="/healthz":
                return self._json(200,health())
            if path=="/v1/status":
                return self._json(200,service.status())
            if path=="/v1/forensics/summary":
                return self._json(200,service.store.summary())
            m=re.fullmatch(r"/v1/(portinatx|pirineo)/api/([a-z][a-z0-9_]{0,35})\.json",path)
            if m:
                domain,part=m.groups()
                if part not in PARTS[domain]:
                    return self._json(404,{"error":"not_found"})
                try:
                    data,fresh,pointer=service.store.read_public(domain,part)
                    return self._send(200,data,freshness=fresh,snapshot=pointer["version"])
                except (OSError,KeyError,ValueError):
                    return self._json(503,{"state":"UNKNOWN","reason":"snapshot not available"})
            return self._json(404,{"error":"not_found"})

        def do_POST(self):
            return self._json(405,{"error":"public API is read-only"})

        def do_OPTIONS(self):
            # Cross-origin reads only; browsers never gain write authority.
            self.send_response(204)
            origin=self.headers.get("Origin")
            if origin in allowed_origins:
                self.send_header("Access-Control-Allow-Origin",origin)
                self.send_header("Access-Control-Allow-Methods","GET, OPTIONS")
                self.send_header("Access-Control-Allow-Headers","Accept, Content-Type")
                self.send_header("Vary","Origin")
            self.send_header("Content-Length","0")
            self.end_headers()
    return Handler


def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("serve","once","status","verify"),nargs="?",default="serve")
    parser.add_argument("--domain",choices=(*DOMAINS,"all"),default="all")
    parser.add_argument("--port",type=int,default=int(os.environ.get("PORT","10000")))
    parser.add_argument("--root",type=Path,default=Path(os.environ.get("NOWCAST_DATA_ROOT","./backend_state")))
    parser.add_argument("--no-workers",action="store_true")
    args=parser.parse_args(argv)
    root=args.root.resolve()
    os.environ.setdefault("PORTINATX_HOME",str(root/"portinatx"))
    os.environ.setdefault("PIRINEO_HOME",str(root/"portinatx"/"pirineo"))
    os.environ.setdefault("PIRINEO_EXTENDED","1")
    if os.environ.get("NOWCAST_REQUIRE_DISK")=="1" and not root.is_mount():
        raise SystemExit("persistent disk required: NOWCAST_DATA_ROOT is not a mount")
    service=Service(root,intervals={"portinatx":int(os.environ.get("PORTINATX_INTERVAL","300")),
                                    "pirineo":int(os.environ.get("PIRINEO_INTERVAL","10800"))})
    if args.command=="status":
        print(json.dumps(service.status(),indent=2));return 0
    if args.command=="verify":
        report = service.store.verify_chain()
        print(json.dumps(report,indent=2))
        return 0 if report["ok"] else 1
    if args.command=="once":
        targets=DOMAINS if args.domain=="all" else (args.domain,)
        failures=0
        for d in targets:
            try:
                print(json.dumps(service.collect_once(d)))
            except Exception as exc:
                failures+=1;print(f"FAILED {d}: {type(exc).__name__}",file=sys.stderr)
        return int(bool(failures))
    server=ThreadingHTTPServer(("0.0.0.0",args.port),handler(service))
    def shutdown(*_):
        service.stop.set()
        threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown)
    signal.signal(signal.SIGINT,shutdown)
    if not args.no_workers:
        service.start()
    print(f"Meteo backend {VERSION} started on port {server.server_port}",flush=True)
    try:
        server.serve_forever(poll_interval=.5)
    finally:
        service.stop.set();server.server_close()
    return 0


if __name__=="__main__":
    raise SystemExit(main())
