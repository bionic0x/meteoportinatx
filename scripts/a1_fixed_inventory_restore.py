"""Read-only repeat of one immutable A1 audit batch after at least 24 h."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile

import a1_drive_recurrent as recurrent
from archive_store import GDriveStore

ANCHOR = {
    "run_id": 50742555555,
    "job_id": 156581597707,
    "attempt": 1,
    "sha": "6667e3ce4670b3626c5918526b70524650fd1bd5",
    "checked_at": "2026-12-21T06:25:53.638934+00:00",
    "manifest_sha256": "5cbef1d943426fb12d7ee794637b81a4c6ee9a9fca68e735f78fb3b8d9030633",
    "restored_files": 253,
    "restored_packages": 5,
}


def repeat(store, *, clock=lambda: datetime.now(timezone.utc), restore=recurrent.restore):
    start = clock()
    anchor = datetime.fromisoformat(ANCHOR["checked_at"])
    earliest = anchor + timedelta(hours=24)
    if start.utcoffset() != timedelta(0):
        raise ValueError("UTC clock required")
    if start < earliest:
        return {"schema": "a1-fixed-inventory-restore/1", "state": "NOT_MATURE",
                "anchor": ANCHOR, "checked_at": start.isoformat(),
                "earliest_utc": earliest.isoformat(), "same_inventory_verified": False,
                "campaign_receipt": False, "forensic_state_durable": False}
    got = restore(store, ANCHOR["manifest_sha256"])
    if (got["manifest_sha256"] != ANCHOR["manifest_sha256"]
            or type(got["restored_files"]) is not int
            or got["restored_files"] != ANCHOR["restored_files"]
            or type(got["restored_packages"]) is not int
            or got["restored_packages"] != ANCHOR["restored_packages"]
            or type(got["pending"]) is not int or got["pending"] != 0
            or got["incomplete"] != [] or got["source"] != "gdrive_only"
            or got["remote_readback_verified"] is not True
            or got["campaign_receipt"] is not False):
        raise ValueError("fixed inventory restore does not reproduce anchor")
    end = clock()
    if end.utcoffset() != timedelta(0) or end < start:
        raise ValueError("invalid repeat chronology")
    return {"schema": "a1-fixed-inventory-restore/1", "state": "PASS",
            "anchor": ANCHOR, "started_at": start.isoformat(), "checked_at": end.isoformat(),
            "elapsed_hours": (start-anchor).total_seconds()/3600,
            "restored_files": got["restored_files"], "restored_packages": got["restored_packages"],
            "source": "gdrive_only", "same_inventory_verified": True,
            "campaign_receipt": False, "forensic_state_durable": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_EVENT_NAME") not in ("schedule", "workflow_dispatch")):
        raise PermissionError("trusted main only")
    now = datetime.now(timezone.utc)
    if now < datetime.fromisoformat(ANCHOR["checked_at"]) + timedelta(hours=24):
        result = repeat(None, clock=lambda: now)
    else:
        with tempfile.TemporaryDirectory(prefix="a1-fixed-", dir=os.environ["RUNNER_TEMP"]) as tmp:
            result = repeat(GDriveStore(state_dir=Path(tmp)/"sessions"))
    result["workflow_run_id"] = os.environ.get("GITHUB_RUN_ID")
    result["workflow_run_attempt"] = os.environ.get("GITHUB_RUN_ATTEMPT")
    result["code_commit"] = os.environ.get("GITHUB_SHA")
    raw = json.dumps(result, sort_keys=True, allow_nan=False) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(raw, encoding="utf-8")
    print(raw, end="")


if __name__ == "__main__":
    main()
