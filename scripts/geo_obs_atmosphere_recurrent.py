#!/usr/bin/env python3
"""Single daily request, append-only, first attempt, pinned prospective capture."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess

from geo_obs_atmosphere_prospective import validate, timing, blob, run_capture, MANIFEST_BLOB
from geo_obs_atmosphere import iso, sha

PREFIX="docs/datos/geo-obs/prospective-requests/"
PROTOCOL=Path("docs/datos/geo-obs/observability-atmosphere-prospective-20261219.json")
SOURCE_PINS={
    "geo_obs_atmosphere.py":"e8fa36e77596152cbdfbe20fe470e966dd46fbcb",
    "geo_obs_atmosphere_prospective.py":"735f8d76f8ed922464858177848e0f64e285f0e2",
}
UTC=timezone.utc

def git(*args):
    return subprocess.check_output(["git",*args],stderr=subprocess.DEVNULL).decode().strip()

def request_day(changes):
    candidates=[(kind,path) for kind,path in changes if path.startswith(PREFIX)]
    if not candidates:return None
    if len(changes)!=1 or len(candidates)!=1 or candidates[0][0]!="A":
        raise ValueError("request must be the only newly added file")
    m=re.fullmatch(re.escape(PREFIX)+r"(\d{4}-\d{2}-\d{2})\.json",candidates[0][1])
    if not m:raise ValueError("invalid request filename")
    return m.group(1)

def parse_request(raw,day):
    obj=json.loads(raw)
    if obj!={"schema":"geo-obs-prospective-request/0.1","target_utc_day":day,
            "protocol_git_blob":MANIFEST_BLOB}:
        raise ValueError("invalid immutable daily request")
    if day<"2026-12-21" or day>"2027-01-10":
        raise ValueError("outside recurrence dates")
    return obj

def check_sources():
    for name,pin in SOURCE_PINS.items():
        if blob(Path(__file__).with_name(name).read_bytes())!=pin:
            raise ValueError("frozen acquisition code changed")
    return validate(PROTOCOL.read_bytes())

def inspect_event(event,attempt):
    if attempt!="1" or event.get("action")!="synchronize":return None
    pr=event["pull_request"];head=pr["head"]
    if pr["number"]!=386 or head["ref"]!="geo-obs-01-contract-probe" or head["repo"]["full_name"]!="bionic0x/meteoportinatx":
        return None
    if git("rev-parse","HEAD")!=head["sha"]:raise ValueError("head checkout mismatch")
    if git("rev-parse","HEAD^")!=event["before"]:return None
    raw=git("diff","--name-status","--no-renames","HEAD^","HEAD")
    changes=[tuple(line.split("\t",1)) for line in raw.splitlines() if line]
    day=request_day(changes)
    if day is not None:
        parse_request(Path(PREFIX+day+".json").read_bytes(),day)
    return day

def status_file(folder,day,status,error=None):
    r={"schema":"geo-obs-prospective-request-status/0.1","target_utc_day":day,"status":status,
       "recorded_utc":iso(datetime.now(UTC)),"commit":os.getenv("GITHUB_SHA"),"ledger_eligible":False}
    if error:r["error_type"]=error
    r["sha256_receipt"]=sha(json.dumps(r,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (folder/"request-status.json").write_text(json.dumps(r,indent=2)+"\n")

def self_test():
    day="2026-12-21";p=PREFIX+day+".json"
    assert request_day([("A",p)])==day
    assert request_day([("M","README.md")]) is None
    for changes in [[("M",p)],[("A",p),("M","README.md")]]:
        try:request_day(changes)
        except ValueError:pass
        else:raise AssertionError("non-append request accepted")
    parse_request(json.dumps({"schema":"geo-obs-prospective-request/0.1","target_utc_day":day,"protocol_git_blob":MANIFEST_BLOB}),day)
    check_sources()
    print("Daily request identity, frozen source and append-only tests PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true");p.add_argument("--inspect-event",type=Path);p.add_argument("--day");p.add_argument("--out",type=Path);a=p.parse_args()
    if a.self_test:self_test();return 0
    if a.inspect_event:
        day=inspect_event(json.loads(a.inspect_event.read_bytes()),os.environ.get("GITHUB_RUN_ATTEMPT",""))
        with open(os.environ["GITHUB_OUTPUT"],"a") as o:o.write("day="+(day or "")+"\n")
        return 0
    if not a.day or not a.out:p.error("daily request and output required")
    if inspect_event(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()),os.environ.get("GITHUB_RUN_ATTEMPT",""))!=a.day:
        raise ValueError("unapproved request execution")
    doc=check_sources()
    a.out.mkdir(parents=True,exist_ok=False)
    now=datetime.now(UTC)
    try:
        run,cutoff=timing(a.day,doc,now)
    except ValueError:
        status_file(a.out,a.day,"CUTOFF_MISSED_OR_OUTSIDE_PERIOD","ValueError");return 2
    if now<run+timedelta(hours=7):
        status_file(a.out,a.day,"TOO_EARLY_FOR_RECURRENT_CAPTURE");return 2
    return run_capture(doc,a.day,a.out)
if __name__=="__main__":raise SystemExit(main())
