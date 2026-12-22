"""Persistent single-host lock and independent append-only checkpoint anchor.

The anchor directory must be on private durable storage independent of Drive.
This is not a distributed lease, and does not permit multiple active hosts.
"""
import argparse
import fcntl
import json
import logging
import os
import re
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone

import li_cloud_queue as queue
import li_cloud_worker as worker
import li_gap_recovery as gap
from archive_store import GDriveStore
from li_cloud_drive_preflight import inspect_root
from li_cloud_store import archive, require, digest
from geo_obs_li_hourly import write_once

HEX=re.compile(r'[0-9a-f]{64}')
NAME=re.compile(r'[0-9]{8}\.json')


def private_dir(path):
    path=Path(path)
    require(not path.is_symlink(),'symlink directory')
    path=archive.private_path(path)
    require(path.is_dir() and path.stat().st_uid==os.getuid()
            and path.stat().st_mode&0o077==0,'owner-only existing directory required')
    return path


@contextmanager
def exclusive(root):
    root=private_dir(root)
    fd=os.open(root/'worker.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


class AnchorJournal:
    def __init__(self,root):
        self.root=private_dir(root)

    def history(self):
        names=sorted(p.name for p in self.root.iterdir())
        require(len(names)<=queue.MAX_ROWS and all(NAME.fullmatch(n) for n in names),
                'invalid anchor inventory')
        previous=(0,None)
        for i,name in enumerate(names,1):
            require(name==f'{i:08d}.json','anchor gap')
            path=self.root/name
            require(not path.is_symlink(),'anchor symlink')
            raw=archive.read_bounded(path,archive.MAX_META)
            row=archive.strict_json(raw)
            require(row.get('schema')=='li-worker-anchor-v1' and row.get('generation')==i
                    and row.get('parent_marker_sha256')==previous[1]
                    and isinstance(row.get('marker_sha256'),str) and HEX.fullmatch(row['marker_sha256']),
                    'anchor chain mismatch')
            body=dict(row);checksum=body.pop('record_sha256',None)
            require(checksum==digest(archive.canonical(body)),'anchor record checksum mismatch')
            previous=(i,row['marker_sha256'])
        return previous

    def append(self,anchor):
        previous=self.history()
        generation,marker=anchor
        require(type(generation) is int and generation==previous[0]+1
                and isinstance(marker,str) and HEX.fullmatch(marker),'nonsequential anchor')
        body=dict(schema='li-worker-anchor-v1',generation=generation,
                  parent_marker_sha256=previous[1],marker_sha256=marker)
        body['record_sha256']=digest(archive.canonical(body))
        write_once(self.root/f'{generation:08d}.json',archive.canonical(body))
        require(self.history()==anchor,'anchor readback mismatch')

    def check_remote(self,store):
        anchor=self.history()
        require(queue.head(store)==anchor,'remote head differs from independent anchor; stop for recovery')
        if anchor[0]:
            queue.load(store,anchor)
        return anchor


class IntentJournal:
    """Independent immutable planned checkpoint digests, including failed attempts."""
    def __init__(self,root):
        self.root=private_dir(root)

    def path(self,anchor):
        generation,marker=anchor
        require(type(generation) is int and 1<=generation<=99999999
                and isinstance(marker,str) and HEX.fullmatch(marker),'invalid intent anchor')
        return self.root/f'{generation:08d}-{marker}.json'

    def body(self,parent,anchor):
        require(anchor[0]==parent[0]+1,'intent successor required')
        return archive.canonical(dict(schema='li-worker-checkpoint-intent-v1',
            parent_generation=parent[0],parent_marker_sha256=parent[1],
            generation=anchor[0],marker_sha256=anchor[1]))

    def prepare(self,parent,anchor):
        path=self.path(anchor);raw=self.body(parent,anchor)
        require(not path.is_symlink(),'intent symlink')
        if not path.exists():
            write_once(path,raw)
        require(archive.read_bounded(path,archive.MAX_META)==raw,'intent readback mismatch')

    def verify(self,parent,anchor):
        path=self.path(anchor)
        require(path.is_file() and not path.is_symlink(),'independent checkpoint intent missing')
        require(archive.read_bounded(path,archive.MAX_META)==self.body(parent,anchor),
                'independent checkpoint intent mismatch')


def recover_successor(store,state_root,journal,expected):
    previous=journal.history()
    require(expected[0]==previous[0]+1 and queue.head(store)==expected,
            'exact single successor required')
    queue.load(store,expected)
    if previous[0]:
        queue.load(store,previous)
    with tempfile.TemporaryDirectory(prefix='.recover-',dir=state_root) as tmp:
        root=Path(tmp);path=root/'queue.sqlite3'
        queue.restore_queue(store,expected,path)
        db=sqlite3.connect(path)
        try:
            queue.reconcile(db,store,root)
        finally:
            db.close()
    journal.append(expected)
    return journal.check_remote(store)


def run_cycle(store,state_root,anchor_root,epoch,clock,acquire=worker.acquire_one):
    """Cold-start the logical queue each tick, under one exclusive host lock.

    state_root must be durable private disk, including retained acquisitions.
    anchor_root is independent of the remote archive, not an ephemeral runner
    directory. Provisioning and cross-host ownership are caller obligations.
    """
    state_root=private_dir(state_root)
    anchor_root=private_dir(anchor_root)
    require(state_root!=anchor_root and state_root not in anchor_root.parents
            and anchor_root not in state_root.parents,'separate state and anchor directories required')
    with exclusive(state_root):
        journal=AnchorJournal(anchor_root)
        pending=state_root/'checkpoint-intents'
        pending.mkdir(mode=0o700,exist_ok=True)
        intents=IntentJournal(pending)
        anchor=journal.history();remote=queue.head(store)
        if remote!=anchor:
            # Remote listing is not trusted by itself: require exact locally persisted intent.
            intents.verify(anchor,remote)
            anchor=recover_successor(store,state_root,journal,remote)
        else:
            anchor=journal.check_remote(store)
        attempts=state_root/'attempts'
        attempts.mkdir(mode=0o700,exist_ok=True)
        private_dir(attempts)
        with tempfile.TemporaryDirectory(prefix='.queue-',dir=state_root) as tmp:
            path=Path(tmp)/'queue.sqlite3'
            if anchor[0]:
                queue.restore_queue(store,anchor,path)
            else:
                fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                os.close(fd)
            db=sqlite3.connect(path)
            try:
                queue.init(db)
                result=worker.tick(db,store,attempts,epoch,anchor,clock,
                                   journal.append,acquire,prepare_anchor=intents.prepare)
                require(journal.check_remote(store)==result['anchor'],'final anchor mismatch')
                return result
            finally:
                db.close()


def recover_anchor(store,state_root,anchor_root,expected):
    """Explicit operator recovery of exactly one independently attested successor."""
    state_root=private_dir(state_root)
    anchor_root=private_dir(anchor_root)
    require(state_root!=anchor_root and state_root not in anchor_root.parents
            and anchor_root not in state_root.parents,'separate state and anchor directories required')
    with exclusive(state_root):
        journal=AnchorJournal(anchor_root)
        return recover_successor(store,state_root,journal,expected)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state-root',type=Path,required=True)
    p.add_argument('--anchor-root',type=Path,required=True)
    p.add_argument('--cutover-utc',type=gap.utc_hour,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if not a.execute:
        print(json.dumps(dict(state='PREVIEW_ONLY',operational=False)));return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        require(os.environ.get('LI_CLOUD_WORKER_APPROVED')=='yes','explicit worker approval required')
        state=private_dir(a.state_root);anchors=private_dir(a.anchor_root)
        sessions=state/'sessions';sessions.mkdir(mode=0o700,exist_ok=True)
        store=GDriveStore(state_dir=private_dir(sessions))
        inspect_root(store,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
        result=run_cycle(store,state,anchors,a.cutover_utc,lambda:datetime.now(timezone.utc))
        # Never publish native receipts or provider diagnostics in public logs.
        print(json.dumps(dict(state=result['state'],attempts=len(result['attempts']),operational=False)))
        return 0 if result['state']=='CYCLE_COMPLETE' else 2
    except BlockingIOError:
        print(json.dumps(dict(state='LOCK_BUSY',operational=False)));return 3
    except Exception as exc:
        print(json.dumps(dict(state='RUNTIME_FAILED',error_type=type(exc).__name__,operational=False)));return 2


if __name__=='__main__':raise SystemExit(main())
