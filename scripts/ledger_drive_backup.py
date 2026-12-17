#!/usr/bin/env python3
"""Private, content-addressed ledger checkpoint transport, not a campaign receipt."""
from __future__ import annotations

import argparse
import fcntl
import gzip
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))
import archive_store as storelib  # noqa: E402
import forecast_ledger as fl  # noqa: E402
from forensic_cycle import private_root  # noqa: E402

MAX_BYTES = 64 * 1024 * 1024
PATH = re.compile(r"(?:local|imported)/(?:forecast|observation)/[a-f0-9]{64}\.json|journal/(?:cycles\.jsonl|restore-receipts/[a-f0-9]{64}\.json)")
# Initial scope deliberately excludes all observations and derived persistence.
# Add sources only in a reviewed change with exact licence/provenance evidence.
ALLOWED = {("forecast", "open-meteo-forecast", "CC-BY-4.0", "open-meteo")}


def private_dir(value):
    root = private_root(str(value))
    if not root.is_dir() or root.stat().st_mode & 0o077:
        raise ValueError("private directory must exist and have mode 0700")
    return root


def gate(ledger):
    for _, record in ledger.records():
        d = record["data"]
        identity = (record["kind"], d.get("source_id"), d.get("source_license"), d.get("provider"))
        if identity not in ALLOWED or d.get("baseline"):
            raise ValueError("source not admitted for cloud checkpoint")
    report = ledger.verify()
    if report["integridad"] != "VERIFICADA":
        raise ValueError("ledger journal not verified")
    return report


def safe_files(root):
    paths = []
    for section in ("local", "imported", "journal"):
        base = root / section
        if base.is_symlink():
            raise ValueError("symlink in ledger")
        if not base.exists():
            continue
        for parent, dirs, names in os.walk(base, followlinks=False):
            for name in dirs + names:
                p = Path(parent, name)
                if p.is_symlink():
                    raise ValueError("symlink in ledger")
                if p.is_dir():
                    continue
                rel = p.relative_to(root).as_posix()
                if not p.is_file() or not PATH.fullmatch(rel):
                    raise ValueError("unexpected ledger file")
                paths.append((rel, p))
    return sorted(paths)


def checkpoint(root):
    root = private_dir(root)
    with (root / ".cycle.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        ledger = fl.Ledger(root)
        paths = safe_files(root)
        report = gate(ledger)
        total = 0
        items = []
        for rel, path in paths:
            total += path.stat().st_size
            if total > MAX_BYTES // 2:
                raise ValueError("checkpoint exceeds bound")
            raw = path.read_bytes()
            items.append({"path": rel, "sha256": storelib.sha256(raw), "hex": raw.hex()})
        payload = fl._canonical({"schema": 1, "files": items})
        if len(payload) > MAX_BYTES:
            raise ValueError("checkpoint exceeds bound")
        return gzip.compress(payload, mtime=0), report


def unpack(raw, dest):
    if len(raw) > MAX_BYTES:
        raise ValueError("checkpoint exceeds bound")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        plain = stream.read(MAX_BYTES + 1)
    if len(plain) > MAX_BYTES:
        raise ValueError("decompressed checkpoint exceeds bound")
    obj = json.loads(plain)
    if set(obj) != {"schema", "files"} or obj["schema"] != 1 or not isinstance(obj["files"], list):
        raise ValueError("invalid checkpoint schema")
    seen = set()
    for item in obj["files"]:
        if set(item) != {"path", "sha256", "hex"}:
            raise ValueError("invalid checkpoint entry")
        rel = item["path"]
        if not PATH.fullmatch(rel) or rel in seen:
            raise ValueError("invalid or duplicate checkpoint path")
        seen.add(rel)
        data = bytes.fromhex(item["hex"])
        if storelib.sha256(data) != item["sha256"]:
            raise ValueError("file digest mismatch")
        fl.Ledger._link_immutable(dest / rel, data)
    ledger = fl.Ledger(dest)
    safe_files(dest)
    return gate(ledger)


def push(root, store):
    raw, report = checkpoint(root)
    digest = storelib.sha256(raw)
    path = "ledger/checkpoints/" + digest + ".json.gz"
    if storelib.check_quota(store.quota(), 1_000_000_000 + len(raw)) is not True:
        raise ValueError("insufficient or unknown quota")
    result = store.put(path, raw)
    actual = store.get(path)
    if actual != raw:
        raise ValueError("remote bytes mismatch")
    with tempfile.TemporaryDirectory(prefix="ledger-check-") as tmp:
        restored = unpack(actual, Path(tmp))
        if restored != report:
            raise ValueError("checkpoint verification mismatch")
    return {"checkpoint_sha256": digest, "records": report["records"], "transport": result,
            "restored_identical": True, "campaign_receipt": False}


def restore(digest, dest, store):
    if not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("invalid checkpoint digest")
    dest = private_root(str(dest))
    if dest.exists():
        raise ValueError("destination must not exist")
    raw = store.get("ledger/checkpoints/" + digest + ".json.gz")
    if storelib.sha256(raw) != digest:
        raise ValueError("checkpoint digest mismatch")
    with tempfile.TemporaryDirectory(prefix=".ledger-restore-", dir=dest.parent) as tmp:
        staged = Path(tmp) / "restored"
        staged.mkdir(mode=0o700)
        report = unpack(raw, staged)
        if dest.exists():
            raise ValueError("destination already exists")
        staged.rename(dest)
    return {"records": report["records"], "integrity": report["integridad"], "campaign_receipt": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push")
    p.add_argument("--root", required=True)
    r = sub.add_parser("restore")
    r.add_argument("--digest", required=True)
    r.add_argument("--dest", required=True)
    args = parser.parse_args()
    try:
        if any(os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS", "RENDER")):
            raise ValueError("private ledger cloud operation forbidden in public runner")
        from drive_setup import read_env
        store = storelib.GDriveStore(env=read_env())
        result = push(args.root, store) if args.cmd == "push" else restore(args.digest, args.dest, store)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print(json.dumps({"status": "FAILED_CLOSED"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
