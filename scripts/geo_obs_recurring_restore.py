#!/usr/bin/env python3
"""Read-only recurring evidence restoration drill, with append-only local audit history."""
import argparse
import datetime as dt
import io
import json
from pathlib import Path
import tempfile
import zipfile
from archive_store import GDriveStore,LocalStore
from alp_radiation_preserve import ARTIFACTS,archive_path,restore_zip
from geo_obs_spatial_operator import canonical,sha

PINS=(17311866460,17306374615,17312282626,17313614425,17316176022)
INTERVAL=dt.timedelta(hours=24)
SCHEMA="geo-obs-private-restore-drill/0.1"


def manifest(pins=PINS):
    return [{"artifact_id":a,"run_id":ARTIFACTS[a][0],"bytes":ARTIFACTS[a][1],"sha256":ARTIFACTS[a][2]} for a in pins]


def load_history(root):
    rows=[]
    for path in sorted(root.glob("restore-*.json")):
        d=json.loads(path.read_bytes());h=d.pop("sha256_receipt")
        if d["schema"]!=SCHEMA or sha(canonical(d))!=h:
            raise ValueError("history receipt integrity failure")
        rows.append((d,h))
    rows.sort(key=lambda x:x[0]["executed_utc"])
    prev=None;seen=set()
    for d,h in rows:
        t=dt.datetime.fromisoformat(d["executed_utc"])
        if t.utcoffset()!=dt.timedelta(0) or d["previous_receipt_sha256"]!=prev or t in seen:
            raise ValueError("history chain/order invalid")
        seen.add(t);prev=h
    return rows


def recurrence(history,source,manifest_sha,now):
    if source!="private_drive_archive":return False
    # Require two most recent successful attempts, same inventory and source,
    # separated >=24h, most recent <=8d. A later failure breaks the streak.
    matches=[d for d,_ in history if d["source"]==source and d["manifest_sha256"]==manifest_sha]
    if len(matches)<2 or any(d["status"]!="PASS" for d in matches[-2:]):return False
    t1,t2=(dt.datetime.fromisoformat(d["executed_utc"]) for d in matches[-2:])
    return t2-t1>=INTERVAL and dt.timedelta(0)<=now-t2<=dt.timedelta(days=8)


def drill(store,root,*,pins=PINS,source="local_archive",now=None,reader=restore_zip):
    root.mkdir(parents=True,exist_ok=True)
    # Caller must serialize recurring invocations (documented flock); exclusive receipt path.
    now=now or dt.datetime.now(dt.timezone.utc)
    if now.utcoffset()!=dt.timedelta(0):raise ValueError("UTC required")
    old=load_history(root)
    if old and now<=dt.datetime.fromisoformat(old[-1][0]["executed_utc"]):
        raise ValueError("nonmonotone audit time")
    items=manifest(pins);msha=sha(canonical(items));rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for item in items:
            aid=item["artifact_id"]
            try:
                path=Path(tmp)/f"{aid}.zip"
                r=reader(store,aid,path)
                raw=path.read_bytes()
                if len(raw)!=item["bytes"] or sha(raw)!=item["sha256"] or r["readback_verified"] is not True:
                    raise ValueError("readback bytes differ")
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    if len(set(z.namelist()))!=len(z.namelist()) or z.testzip() is not None:
                        raise ValueError("bad ZIP")
                rows.append({**item,"status":"PASS","readback_verified":True})
            except Exception as exc:
                # Do not log request URLs, OAuth tokens, or provider response bodies.
                rows.append({**item,"status":"FAIL","readback_verified":False,"error_type":type(exc).__name__})
    d={"schema":SCHEMA,"executed_utc":now.isoformat(),"source":source,
       "manifest_sha256":msha,"inventory":items,"files":rows,
       "status":"PASS" if all(x["status"]=="PASS" for x in rows) and rows else "FAIL",
       "previous_receipt_sha256":old[-1][1] if old else None,"read_only":True,
       "operational":False,"ledger_eligible":False}
    d["recurring_restore_verified"]=recurrence(old+[(d,None)],source,msha,now)
    d["sha256_receipt"]=sha(canonical(d))
    path=root/("restore-"+now.strftime("%Y%m%dT%H%M%S.%fZ")+".json")
    with path.open("x",encoding="utf-8") as f:json.dump(d,f,indent=2,allow_nan=False);f.write("\n")
    return d


def self_test():
    import unittest.mock as mock
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);store=LocalStore(root/"objects")
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("receipt.json",'{"synthetic":true}')
        raw=b.getvalue();aid=123;pin=(456,len(raw),sha(raw));t=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
        with mock.patch.dict(ARTIFACTS,{aid:pin}):
            rel=archive_path(aid,pin[0],pin[2]);store.put(rel,raw)
            first=drill(store,root/"history",pins=(aid,),source="local_archive",now=t)
            assert first["status"]=="PASS" and not first["recurring_restore_verified"]
            second=drill(store,root/"history",pins=(aid,),source="local_archive",now=t+INTERVAL)
            assert second["status"]=="PASS" and not second["recurring_restore_verified"]
            (store.root/rel).write_bytes(b"corrupt")
            failed=drill(store,root/"history",pins=(aid,),source="local_archive",now=t+2*INTERVAL)
            assert failed["status"]=="FAIL" and not failed["recurring_restore_verified"]
            assert len(load_history(root/"history"))==3
            # Pure policy test: synthetic history never claimed as a real restore.
            examples=[({"source":"private_drive_archive","manifest_sha256":"a","status":"PASS","executed_utc":x.isoformat()},None)
                      for x in (t,t+INTERVAL)]
            assert recurrence(examples,"private_drive_archive","a",t+INTERVAL)
            assert not recurrence(examples,"local_archive","a",t+INTERVAL)
            examples[-1][0]["status"]="FAIL"
            assert not recurrence(examples,"private_drive_archive","a",t+INTERVAL)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--self-test",action="store_true")
    p.add_argument("--backend",choices=("gdrive","local"));p.add_argument("--root",type=Path);p.add_argument("--history",type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return 0
    if not a.backend or not a.history or (a.backend=="local" and not a.root):p.error("backend, history and local root if applicable required")
    store=GDriveStore() if a.backend=="gdrive" else LocalStore(a.root)
    d=drill(store,a.history,source="private_drive_archive" if a.backend=="gdrive" else "local_archive")
    print(json.dumps({k:v for k,v in d.items() if k not in ("files","inventory")}))
    return 0 if d["status"]=="PASS" else 2


if __name__=="__main__":
    raise SystemExit(main())
