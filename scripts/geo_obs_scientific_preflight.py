"""Trusted-host read-only scientific and private restore acceptance handoff."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def restore_status(history, inventory, now):
    """Check integrity and recurrence, not authenticity of caller-supplied history."""
    if now.utcoffset()!=dt.timedelta(0) or not inventory:
        raise ValueError("UTC and nonempty pinned inventory required")
    target=sha(canonical(inventory))
    prior=None
    last=None
    matches=[]
    for row,pin in history:
        if sha(canonical(row))!=pin or row.get("previous_receipt_sha256")!=prior:
            raise ValueError("receipt integrity/chain")
        stamp=dt.datetime.fromisoformat(row["executed_utc"])
        if stamp.utcoffset()!=dt.timedelta(0) or stamp>now or (last is not None and stamp<=last):
            raise ValueError("receipt chronology")
        if row.get("schema")!="geo-obs-private-restore-drill/0.1" or row.get("read_only") is not True or any(row.get(k) is not False for k in ("operational","ledger_eligible")):
            raise ValueError("restore scope")
        inv=row["inventory"]
        if not inv or row["manifest_sha256"]!=sha(canonical(inv)):
            raise ValueError("manifest identity")
        files=row["files"]
        if len(files)!=len(inv) or len({x["artifact_id"] for x in inv})!=len(inv):
            raise ValueError("restore inventory cardinality")
        for a,b in zip(inv,files):
            if any(a[k]!=b.get(k) for k in ("artifact_id","run_id","bytes","sha256")):
                raise ValueError("restored file identity")
            if b.get("status") not in ("PASS","FAIL") or b.get("readback_verified") is not (b["status"]=="PASS"):
                raise ValueError("readback status")
        ok=all(b["status"]=="PASS" for b in files)
        if row.get("status")!=("PASS" if ok else "FAIL"):
            raise ValueError("inconsistent receipt status")
        if row.get("source")=="private_drive_archive" and row["manifest_sha256"]==target:
            if inv!=inventory:
                raise ValueError("inventory mismatch")
            matches.append((stamp,ok,pin))
        prior=pin
        last=stamp
    recent=matches[-2:]
    verified=(len(recent)==2 and all(r[1] for r in recent)
              and recent[1][0]-recent[0][0]>=dt.timedelta(hours=24)
              and dt.timedelta(0)<=now-recent[1][0]<=dt.timedelta(days=8))
    return {"inventory_sha256":target,"history_receipts":len(history),
            "matching_private_receipts":len(matches),
            "last_two_pins":[r[2] for r in recent],
            "recurring_restore_history_verified":verified,
            "actual_readback_verified_this_run":False,
            "history_authority_independently_verified":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sha",required=True)
    p.add_argument("--evidence",required=True)
    p.add_argument("--history",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--restore",action="store_true",help="explicit trusted-host private Drive readback")
    a=p.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}",a.sha):
        p.error("exact commit required")
    if not re.fullmatch(r"docs/datos/geo-obs/alpha-evidence-[a-zA-Z0-9_-]+\.json",a.evidence):
        p.error("tracked alpha evidence path required")
    root=Path(__file__).resolve().parents[1]
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],timeout=30)
    if git("rev-parse","HEAD").decode().strip()!=a.sha or git("status","--porcelain","--untracked-files=all"):
        raise ValueError("exact clean checkout required")
    if any(root==x.resolve() or root in x.resolve().parents for x in (a.history,a.out)):
        raise ValueError("private history and report must be outside checkout")
    raw=git("show",a.sha+":"+a.evidence)
    from geo_obs_alpha_gate import evaluate
    from geo_obs_recurring_restore import drill,load_history,manifest
    from archive_store import GDriveStore
    decision=evaluate(json.loads(raw))
    attempted=False
    actual=False
    error=None
    a.history.mkdir(parents=True,exist_ok=True)
    import fcntl
    with (a.history/".preflight.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.restore:
            attempted=True
            try:
                receipt=drill(GDriveStore(),a.history,source="private_drive_archive")
                actual=receipt["status"]=="PASS"
            except Exception as exc:
                error=type(exc).__name__
        now=dt.datetime.now(dt.timezone.utc)
        check=restore_status(load_history(a.history),manifest(),now)
    check["actual_readback_verified_this_run"]=actual
    blockers=bool(decision["advertised_stream_blockers"] or not decision["owner_approval"]
                  or not check["recurring_restore_history_verified"] or (attempted and not actual))
    report={"schema":"geo-obs-scientific-preflight/1","commit":a.sha,
            "checked_utc":now.isoformat(),"evidence_path":a.evidence,
            "evidence_sha256":sha(raw),"alpha_decision":decision,"restore":check,
            "restore_attempted":attempted,"restore_error_type":error,
            "status":"NO_GO" if blockers else "MANUAL_SCIENTIFIC_REVIEW_REQUIRED",
            "exact_live_ci_verified":False,"physical_validation":False,
            "operational":False,"ledger_eligible":False,"publication_authorized":False}
    report["sha256_receipt"]=sha(canonical(report))
    with a.out.open("x",encoding="utf-8") as f:json.dump(report,f,allow_nan=False,sort_keys=True);f.write("\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("alpha_decision","restore")},sort_keys=True))
    return 2 if report["status"]=="NO_GO" else 0


if __name__=="__main__":
    raise SystemExit(main())
