"""Research-only seven-slot cold archive verification. No acquisition or scheduler."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import tempfile

import security259_archive_restore as restore

CAP = 224 * 1024**2
SLOTS = 7


def plan(records):
    slots = [[] for _ in range(SLOTS)]
    totals = [0] * SLOTS
    for r in sorted(records, key=lambda x: (-x.size, x.artifact)):
        i = min(range(SLOTS), key=lambda k: (totals[k], k))
        restore.require(totals[i] + r.size <= CAP, "weekly transfer budget")
        slots[i].append(r)
        totals[i] += r.size
    return slots


def read_checked(store, key, size, digest):
    info = store.stat(key)
    restore.require(info is not None and info["size"] == size
                    and info["sha256"] == digest, "archive metadata mismatch")
    raw = store.get(key)
    restore.require(len(raw) == size and hashlib.sha256(raw).hexdigest() == digest,
                    "archive byte mismatch")
    return raw


def spool(store, record, root):
    if record.artifact != restore.MULTIPART_ID:
        (root / record.name).write_bytes(read_checked(
            store, record.name, record.size, record.sha))
        return
    folder = root / f"security-259-{record.artifact}-multipart"
    folder.mkdir(mode=0o700)
    key = folder.name + "/manifest.json"
    info = store.stat(key)
    restore.require(info is not None and 0 < info["size"] <= 8192, "manifest size")
    raw = read_checked(store, key, info["size"], restore.MANIFEST_SHA)
    m = json.loads(raw)
    restore.require(m["source_artifact_id"] == record.artifact
                    and m["source_run_id"] == record.run
                    and m["original_name"] == record.name
                    and m["original_bytes"] == record.size
                    and m["original_sha256"] == record.sha
                    and len(m["parts"]) == 7, "manifest identity mismatch")
    (folder / "manifest.json").write_bytes(raw)
    offset = 0
    for i, part in enumerate(m["parts"], 1):
        name = f"{record.name}.part{i:03d}"
        restore.require(part["name"] == name and part["offset"] == offset
                        and 0 < part["bytes"] <= 32*1024**2, "part bounds")
        offset += part["bytes"]
        restore.require(offset <= record.size, "aggregate part cap")
        # A duplicate in the backend must fail closed; never choose by name alone.
        prefix = folder.name + "/"
        names = [n for n in (name, name+".bin") if store.stat(prefix+n) is not None]
        restore.require(len(names) == 1, "missing or ambiguous part")
        (folder / names[0]).write_bytes(read_checked(
            store, prefix+names[0], part["bytes"], part["sha256"]))
    restore.require(offset == record.size, "multipart total")


def audit_store(store, records, day, scratch):
    """Read-only backend contract; each logical object gets fresh private scratch."""
    chosen = plan(records)[day.weekday()]
    restore.require(Path(scratch).is_dir() and not Path(scratch).is_symlink(),
                    "private scratch required")
    results = []
    for r in chosen:
        try:
            with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                root = Path(tmp) / "input"
                root.mkdir(mode=0o700)
                spool(store, r, root)
                result = restore.stage(r, root, Path(tmp)/"restored.zip",
                                       multipart=r.artifact == restore.MULTIPART_ID)
        except Exception as exc:
            result = {"artifact_id": r.artifact, "state": "UNKNOWN",
                      "error_type": type(exc).__name__}
        results.append(result)
    return {"schema": "security259-cold-slot/1", "utc_day": day.isoformat(),
            "slot": day.weekday(), "planned_bytes": sum(r.size for r in chosen),
            "results": results, "status": "SLOT_PASS" if all(
                r["state"] == "OFFLINE_RESTORE_PASS" for r in results) else "SLOT_UNKNOWN",
            "recurrence_certified": False, "operational": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--utc-day", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    slots = plan(restore.load_index().values())
    print(json.dumps({"state": "PLAN_ONLY", "slot": args.utc_day.weekday(),
                      "slots": [[r.artifact for r in s] for s in slots],
                      "bytes": [sum(r.size for r in s) for s in slots],
                      "recurrence_certified": False, "operational": False}, sort_keys=True))


if __name__ == "__main__":
    main()
