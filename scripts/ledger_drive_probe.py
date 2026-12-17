#!/usr/bin/env python3
"""Real Drive transport test using synthetic records, never a scientific ledger."""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import ledger_drive_backup as backup


class ProbeStore:
    """Constrain all operations to the isolated pruebas namespace."""
    def __init__(self, store):
        self.store = store

    @staticmethod
    def path(rel):
        prefix = backup.PREFIX + "/"
        if not rel.startswith(prefix):
            raise ValueError("outside probe scope")
        tail = rel[len(prefix):]
        if not re.fullmatch(r"objects/[a-f0-9]{2}/[a-f0-9]{64}|manifests/[a-f0-9]{64}\.json", tail):
            raise ValueError("invalid probe path")
        return "pruebas/ledger-incremental-v1/" + tail

    def stat(self, rel):
        return self.store.stat(self.path(rel))

    def put(self, rel, raw):
        return self.store.put(self.path(rel), raw)

    def get(self, rel):
        return self.store.get(self.path(rel))

    def quota(self):
        return self.store.quota()


def run():
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")):
        raise ValueError("trusted main workflow required")
    with tempfile.TemporaryDirectory(prefix="synthetic-ledger-", dir=os.environ["RUNNER_TEMP"]) as tmp:
        base = Path(tmp)
        root = base / "ledger"
        root.mkdir(mode=0o700)
        now = datetime.now(timezone.utc)
        led = backup.fl.Ledger(root, clock=lambda: now)
        payload = {
            "event_id": "synthetic-drive-probe", "domain": "portinatx", "site_id": "synthetic",
            "lat": 39.1, "lon": 1.5, "issued_at": backup.fl._iso(now - timedelta(hours=1)),
            "provider_run_at": backup.fl._iso(now - timedelta(hours=2)),
            "valid_from": backup.fl._iso(now + timedelta(hours=1)),
            "valid_to": backup.fl._iso(now + timedelta(hours=2)),
            "provider": "synthetic", "model": "transport-probe", "family": "synthetic",
            "variable": "precipitation_mm", "unit": "mm", "mode": "amount",
            "prediction": 5.0, "source_id": "synthetic-drive-probe",
            "source_license": "SYNTHETIC", "baseline": False,
        }
        added = led.add("forecast", payload)
        led.append_journal("OK", [added["id"]])
        store = ProbeStore(backup.storelib.GDriveStore(state_dir=base / "sessions"))
        # Test-only source gate, confined to this process and ProbeStore namespace.
        with patch.object(backup, "ALLOWED", {("forecast", "synthetic-drive-probe", "SYNTHETIC", "synthetic")}):
            first = backup.push_incremental(root, store)
            second = backup.push_incremental(root, store)
            if second["new_objects"] != 0 or first["manifest_sha256"] != second["manifest_sha256"]:
                raise ValueError("deduplication failed")
            dest = base / "restored"
            result = backup.restore_incremental(first["manifest_sha256"], dest, store)
            restored = backup.fl.Ledger(dest)
            if (not result["full_restore_verified"] or led.verify() != restored.verify()
                    or list(led.records()) != list(restored.records())
                    or led.journal_path.read_bytes() != restored.journal_path.read_bytes()):
                raise ValueError("restore mismatch")
        return {"status": "SYNTHETIC_TRANSPORT_PASS", "records": result["records"],
                "new_objects_first": first["new_objects"], "new_objects_second": second["new_objects"],
                "restore_verified": True, "scientific_records": 0, "campaign_receipt": False}


if __name__ == "__main__":
    try:
        print(json.dumps(run(), sort_keys=True))
    except Exception as exc:
        print(json.dumps({"status": "FAILED_CLOSED", "error_type": type(exc).__name__}))
        sys.exit(1)
