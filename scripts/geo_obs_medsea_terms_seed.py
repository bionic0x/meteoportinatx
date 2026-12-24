#!/usr/bin/env python3
"""Owner-local, exact PDF import with the existing archive OAuth. No credential output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from archive_store import GDriveStore, LocalStore

EXPECTED = "69346e13c1bc78f3083cfaa9f7527bd73f61297ae2042608c78020e763643899"
SIZE = 383015
PREFIX = "geo/runs/cmems-licence-runner-20261221"
ENV = ("GDRIVE_CLIENT_ID", "GDRIVE_CLIENT_SECRET", "GDRIVE_REFRESH_TOKEN", "GDRIVE_FOLDER_ID")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def validate_pdf(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != SIZE:
        raise ValueError("reviewed PDF size or identity mismatch")
    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-") or len(raw) != SIZE or sha(raw) != EXPECTED:
        raise ValueError("reviewed PDF SHA mismatch")
    return raw

def seed(store, raw, expected, size, prefix):
    if len(raw) != size or sha(raw) != expected:
        raise ValueError("source integrity mismatch")
    rel = f"{prefix}/{expected}-terms"
    previous = store.stat(rel)
    if previous is not None and (previous.get("sha256") != expected or previous.get("size") != size):
        raise ValueError("archive conflict, refusing overwrite")
    if previous is None:
        store.put(rel, raw)
    meta = store.stat(rel)
    if meta is None or meta.get("sha256") != expected or meta.get("size") != size:
        raise ValueError("archive metadata verification failed")
    back = store.get(rel)
    if back != raw:
        raise ValueError("archive byte readback mismatch")
    return {"status": "BYTE_READBACK_VERIFIED", "archive_path": rel, "sha256": expected,
            "bytes": size, "existing": previous is not None, "scope_changed": False}

def selftest():
    raw = b"synthetic test only"
    h = sha(raw)
    with tempfile.TemporaryDirectory() as tmp:
        store = LocalStore(tmp)
        assert not seed(store, raw, h, len(raw), "test")["existing"]
        assert seed(store, raw, h, len(raw), "test")["existing"]
        for invalid in (raw+b"!", b"x"*len(raw)):
            try:
                seed(store, invalid, h, len(raw), "test")
            except ValueError:
                pass
            else:
                raise AssertionError("altered bytes accepted")
        (Path(tmp)/"test"/f"{h}-terms").write_bytes(b"corrupt")
        try:
            seed(store, raw, h, len(raw), "test")
        except ValueError:
            pass
        else:
            raise AssertionError("archive conflict overwritten")
    print("PASS local synthetic idempotence, integrity, conflict and readback")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path)
    parser.add_argument("--apply", action="store_true", help="explicitly write the one reviewed PDF")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        if args.pdf or args.apply:
            parser.error("--self-test is offline only")
        selftest()
        return 0
    if not args.pdf:
        parser.error("--pdf is required")
    try:
        raw = validate_pdf(args.pdf)
        if not args.apply:
            print(json.dumps({"status": "LOCAL_PDF_VERIFIED_ONLY", "sha256": EXPECTED,
                              "bytes": SIZE, "network_used": False}))
            return 0
        missing = [k for k in ENV if not os.environ.get(k)]
        if missing:
            print(json.dumps({"status": "MISSING_EXISTING_LOCAL_OAUTH", "missing_variable_names": missing}))
            return 2
        # Isolate resumable-session state to prevent accidental reuse for a different path.
        with tempfile.TemporaryDirectory() as state:
            store = GDriveStore(state_dir=state)
            receipt = seed(store, raw, EXPECTED, SIZE, PREFIX)
        print(json.dumps(receipt, sort_keys=True))
        return 0
    except Exception as exc:
        # Never log exception bodies, tokens, sessions or local environment values.
        print(json.dumps({"status": "BLOCKED", "error_type": type(exc).__name__}))
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
