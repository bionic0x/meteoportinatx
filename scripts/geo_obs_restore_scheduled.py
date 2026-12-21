"""Trusted-host periodic restore adapter; no public Actions or credential changes."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess

from geo_obs_scientific_preflight import restore_status

MIN_INTERVAL=dt.timedelta(hours=24)
TARGET_INTERVAL=dt.timedelta(days=7)


def due(history,inventory,now):
    audit=restore_status(history,inventory,now)
    # Any recent attempt, including a failed attempt, limits new acquisitions.
    if not history:
        return True,"FIRST_ATTEMPT",audit
    last=dt.datetime.fromisoformat(history[-1][0]["executed_utc"])
    age=now-last
    if age<MIN_INTERVAL:
        return False,"SKIP_MIN_INTERVAL",audit
    if age<TARGET_INTERVAL and audit["recurring_restore_history_verified"]:
        return False,"SKIP_NOT_DUE",audit
    return True,"DUE",audit


def scheduled(history_dir,inventory,loader,run,now):
    history_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    if history_dir.stat().st_mode & 0o077:
        raise PermissionError("private history directory permissions required")
    # Same lock as scientific preflight; never run alongside unlocked legacy drill.
    with (history_dir/".preflight.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        history=loader(history_dir)
        needed,reason,audit=due(history,inventory,now)
        if not needed:
            return {"status":reason,"readback_attempted":False,"recurrence":audit}
        result=run(history_dir,now)
        final=restore_status(loader(history_dir),inventory,dt.datetime.now(dt.timezone.utc))
        return {"status":result["status"],"readback_attempted":True,
                "receipt_sha256":result["sha256_receipt"],"recurrence":final}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha",required=True)
    parser.add_argument("--history",required=True,type=Path)
    args=parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}",args.sha):
        parser.error("exact certified source SHA required")
    root=Path(__file__).resolve().parents[1]
    hist=args.history.resolve()
    if root==hist or root in hist.parents:
        parser.error("private history outside checkout required")
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],timeout=30)
    if git("rev-parse","HEAD").decode().strip()!=args.sha or git("status","--porcelain","--untracked-files=all"):
        raise ValueError("exact clean checkout required")
    from geo_obs_recurring_restore import drill,load_history,manifest
    from archive_store import GDriveStore
    os.umask(0o077)
    def readback(path,now):
        return drill(GDriveStore(),path,source="private_drive_archive",now=now)
    result=scheduled(hist,manifest(),load_history,readback,dt.datetime.now(dt.timezone.utc))
    # Only small sanitized status, never private files, URLs or OAuth material.
    print(json.dumps({"schema":"geo-obs-scheduled-restore/1","commit":args.sha,
                      "status":result["status"],"readback_attempted":result["readback_attempted"],
                      "recurring_restore_history_verified":result["recurrence"]["recurring_restore_history_verified"],
                      "scheduler_execution_certified":False,"physical_validation":False,
                      "operational":False,"ledger_eligible":False},sort_keys=True))
    return 2 if result["status"]=="FAIL" else 0


if __name__=="__main__":
    raise SystemExit(main())
