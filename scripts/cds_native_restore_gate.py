"""Read-only native CDS restore. Never reads the owner handoff ZIP or calls CDS."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile

import copernicus_native as cds
from cds_owner_import import ROOT

FINGERPRINT = "b91c8e8681fdcf9fbfedc2e458978725302b0b3e818881c179f282b814c211a7"


def audit(store):
    receipts = []
    for req in cds.plan("alice"):
        result = cds.restore(store, req)
        if result is None:
            raise ValueError("native block missing")
        receipts.append(result)
    fingerprint = hashlib.sha256(
        "\n".join(sorted(r["sha256"] for r in receipts)).encode("ascii")
    ).hexdigest()
    fields = sum(r["grib_messages"] for r in receipts)
    size = sum(r["bytes"] for r in receipts)
    if (len(receipts), fields, size, fingerprint) != (9, 71760, 9859200, FINGERPRINT):
        raise ValueError("frozen native inventory mismatch")
    return {"schema": "cds-native-restore/1", "state": "NATIVE_RESTORE_VERIFIED",
            "blocks": len(receipts), "fields": fields, "bytes": size,
            "source_fingerprint": fingerprint, "cds_requests_performed": 0,
            "native_archive_mutated": False, "operational": False,
            "ledger_eligible": False, "recurrence_certified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if (os.getenv("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
                or os.getenv("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
                or os.getenv("GITHUB_EVENT_NAME") not in ("push", "workflow_dispatch")
                or os.getenv("GDRIVE_FOLDER_ID") != ROOT):
            raise PermissionError("authorized private restore only")
        from archive_store import GDriveStore
        with tempfile.TemporaryDirectory() as state:
            report = audit(GDriveStore(state_dir=state))
    except Exception as exc:
        report = {"schema": "cds-native-restore/1", "state": "UNKNOWN",
                  "error_type": type(exc).__name__, "operational": False,
                  "ledger_eligible": False, "recurrence_certified": False}
    args.out.write_bytes(cds.encode(report))
    print(report["state"])
    return int(report["state"] == "UNKNOWN")


if __name__ == "__main__":
    raise SystemExit(main())
