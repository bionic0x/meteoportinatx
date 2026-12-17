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


# Immutable blocks: only new content is sent. The journal's full blocks remain
# unchanged as it grows. Manifests are committed last; partial uploads are orphans.
BLOCK = 1024 * 1024
MAX_MANIFEST = 32 * 1024 * 1024
MAX_TOTAL = 4 * 1024 * 1024 * 1024
PREFIX = "ledger/incremental-v1"


def _object(digest):
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("invalid digest")
    return PREFIX + "/objects/" + digest[:2] + "/" + digest


def _manifest_path(digest):
    _object(digest)
    return PREFIX + "/manifests/" + digest + ".json"


def _put_checked(store, path, raw):
    digest = storelib.sha256(raw)
    old = store.stat(path)
    if old is not None:
        if old.get("sha256") != digest or old.get("size") != len(raw):
            raise ValueError("remote object conflict")
        return False
    store.put(path, raw)
    new = store.stat(path)
    if not new or new.get("sha256") != digest or new.get("size") != len(raw):
        raise ValueError("remote object not verified")
    return True


def _stage(root, staged):
    # All writers must honor the same lock, or be stopped by the operator.
    root = private_dir(root)
    with (root / ".cycle.lock").open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        paths = safe_files(root)
        original = gate(fl.Ledger(root))
        total = 0
        for rel, source in paths:
            total += source.stat().st_size
            if total > MAX_TOTAL:
                raise ValueError("ledger exceeds incremental bound")
            dest = staged / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as inp, dest.open("xb") as out:
                copied = 0
                while data := inp.read(BLOCK):
                    copied += len(data)
                    if copied > source.stat().st_size or copied > MAX_TOTAL:
                        raise ValueError("source changed during staging")
                    out.write(data)
            if copied != source.stat().st_size:
                raise ValueError("source changed during staging")
        if safe_files(root) != paths or gate(fl.Ledger(staged)) != original:
            raise ValueError("ledger changed during staging")
    return original


def _inventory(staged):
    files = []
    total = 0
    for rel, path in safe_files(staged):
        chunks = []
        size = 0
        with path.open("rb") as stream:
            while raw := stream.read(BLOCK):
                size += len(raw)
                chunks.append(storelib.sha256(raw))
        total += size
        if total > MAX_TOTAL or not size:
            raise ValueError("invalid file size or archive bound")
        files.append({"path": rel, "size": size, "chunks": chunks})
    manifest = fl._canonical({"schema": 1, "block": BLOCK, "files": files})
    if len(manifest) > MAX_MANIFEST:
        raise ValueError("manifest exceeds bound")
    return manifest


def push_incremental(root, store):
    with tempfile.TemporaryDirectory(prefix="ledger-incremental-") as tmp:
        staged = Path(tmp)
        report = _stage(root, staged)
        manifest = _inventory(staged)
        digest = storelib.sha256(manifest)
        files = json.loads(manifest)["files"]
        new_objects = reused = uploaded_bytes = 0
        # Quota check is deliberately conservative; may reject when dedup
        # would fit. No remote writes until the entire staged ledger passes.
        needed = sum(f["size"] for f in files) + len(manifest)
        if storelib.check_quota(store.quota(), 1_000_000_000 + needed) is not True:
            raise ValueError("insufficient or unknown quota")
        for item in files:
            with (staged / item["path"]).open("rb") as stream:
                for expected in item["chunks"]:
                    raw = stream.read(BLOCK)
                    if storelib.sha256(raw) != expected:
                        raise ValueError("staged bytes changed")
                    if _put_checked(store, _object(expected), raw):
                        new_objects += 1
                        uploaded_bytes += len(raw)
                    else:
                        reused += 1
                if stream.read(1):
                    raise ValueError("staged bytes changed")
        _put_checked(store, _manifest_path(digest), manifest)
        if store.get(_manifest_path(digest)) != manifest:
            raise ValueError("remote manifest mismatch")
    return {"manifest_sha256": digest, "records": report["records"],
            "new_objects": new_objects, "reused_objects": reused,
            "uploaded_object_bytes": uploaded_bytes, "remote_checksum_verified": True,
            "full_restore_verified": False, "campaign_receipt": False}


def _parse_manifest(raw, digest):
    if len(raw) > MAX_MANIFEST or storelib.sha256(raw) != digest:
        raise ValueError("manifest digest or size mismatch")
    obj = json.loads(raw)
    if (not isinstance(obj, dict) or set(obj) != {"schema", "block", "files"}
            or obj["schema"] != 1 or obj["block"] != BLOCK
            or not isinstance(obj["files"], list) or fl._canonical(obj) != raw):
        raise ValueError("invalid incremental manifest")
    seen = set()
    total = 0
    for item in obj["files"]:
        if not isinstance(item, dict) or set(item) != {"path", "size", "chunks"}:
            raise ValueError("invalid file entry")
        rel, size, chunks = item["path"], item["size"], item["chunks"]
        if (not isinstance(rel, str) or not PATH.fullmatch(rel) or rel in seen
                or type(size) is not int or not 0 < size <= MAX_TOTAL
                or not isinstance(chunks, list) or len(chunks) != (size + BLOCK - 1) // BLOCK):
            raise ValueError("invalid path, size or block count")
        seen.add(rel)
        total += size
        if total > MAX_TOTAL:
            raise ValueError("archive exceeds bound")
        for chunk in chunks:
            _object(chunk)
    return obj["files"]


def restore_incremental(digest, dest, store):
    dest = private_root(str(dest))
    if dest.exists():
        raise ValueError("destination must not exist")
    raw = store.get(_manifest_path(digest))
    files = _parse_manifest(raw, digest)
    with tempfile.TemporaryDirectory(prefix=".ledger-incremental-restore-", dir=dest.parent) as tmp:
        staged = Path(tmp) / "restored"
        staged.mkdir(mode=0o700)
        for item in files:
            path = staged / item["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            remaining = item["size"]
            with path.open("xb") as stream:
                for expected in item["chunks"]:
                    data = store.get(_object(expected))
                    if len(data) != min(remaining, BLOCK) or storelib.sha256(data) != expected:
                        raise ValueError("remote block digest or size mismatch")
                    stream.write(data)
                    remaining -= len(data)
                stream.flush()
                os.fsync(stream.fileno())
        report = gate(fl.Ledger(staged))
        if _inventory(staged) != raw or dest.exists():
            raise ValueError("restored tree mismatch or destination exists")
        staged.rename(dest)
    return {"records": report["records"], "integrity": report["integridad"],
            "full_restore_verified": True, "campaign_receipt": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push")
    p.add_argument("--root", required=True)
    r = sub.add_parser("restore")
    r.add_argument("--digest", required=True)
    r.add_argument("--dest", required=True)
    ip = sub.add_parser("push-incremental")
    ip.add_argument("--root", required=True)
    ir = sub.add_parser("restore-incremental")
    ir.add_argument("--digest", required=True)
    ir.add_argument("--dest", required=True)
    args = parser.parse_args()
    try:
        if any(os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS", "RENDER")):
            raise ValueError("private ledger cloud operation forbidden in public runner")
        from drive_setup import read_env
        store = storelib.GDriveStore(env=read_env())
        if args.cmd == "push":
            result = push(args.root, store)
        elif args.cmd == "restore":
            result = restore(args.digest, args.dest, store)
        elif args.cmd == "push-incremental":
            result = push_incremental(args.root, store)
        else:
            result = restore_incremental(args.digest, args.dest, store)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError):
        print(json.dumps({"status": "FAILED_CLOSED"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
