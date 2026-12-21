"""Portable logical checkpoints of a private SQLite LI queue.

Single-writer contract only. Drive is not a distributed lock. No scheduler,
live acquisition, credential access, or automatic remote writes in this module.
"""
import math
import re
import sqlite3
import tempfile
from pathlib import Path
from datetime import timezone

import li_gap_recovery as gap
from li_cloud_store import archive, digest, object_key, put_checked, readback, require, restore

PREFIX='li-cloud-v1/state'
MAX_ROWS=20000
MAX_STATE=8*1024**2
GEN=re.compile(r'[0-9]{8}\.json')
HEX=re.compile(r'[0-9a-f]{64}')


def init(db):
    db.execute('CREATE TABLE IF NOT EXISTS cloud_hours (start TEXT PRIMARY KEY, tries INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0, receipt TEXT, marker TEXT)')
    db.commit()


def seed(db,start,end,now):
    rows=gap.interval(start,end,now)
    db.executemany('INSERT OR IGNORE INTO cloud_hours(start) VALUES(?)',[(h.isoformat(),) for h in rows])
    db.commit()


def rows(db):
    data=[list(r) for r in db.execute('SELECT start,tries,due,receipt,marker FROM cloud_hours ORDER BY start LIMIT ?', (MAX_ROWS+1,))]
    validate(data)
    return data


def validate(data):
    require(isinstance(data,list) and len(data)<=MAX_ROWS,'queue row cap')
    previous=''
    for row in data:
        require(isinstance(row,list) and len(row)==5,'queue row schema')
        start,tries,due,receipt,marker=row
        require(isinstance(start,str) and gap.utc_hour(start).isoformat()==start and start>previous,'noncanonical or duplicate hour')
        require(type(tries) is int and 0<=tries<=1000000 and type(due) in (float,int)
                and math.isfinite(due) and 0<=due<=10**11,'retry bounds')
        require((receipt is None and marker is None) or
                (isinstance(receipt,str) and isinstance(marker,str) and HEX.fullmatch(receipt) and HEX.fullmatch(marker)),
                'proof pair required')
        previous=start


def fail(db,start,now):
    require(now.utcoffset() is not None,'aware time required')
    row=db.execute('SELECT tries,receipt FROM cloud_hours WHERE start=?',(start,)).fetchone()
    require(row is not None and row[1] is None,'unknown or already archived hour')
    tries=row[0]+1
    due=now.timestamp()+min(21600,900*2**min(tries-1,5))
    db.execute('UPDATE cloud_hours SET tries=?,due=? WHERE start=?',(tries,due,start));db.commit()


def verify_proof(store,start,receipt,marker,root):
    with tempfile.TemporaryDirectory(prefix='.queue-proof-',dir=root) as tmp:
        result=restore(store,start,receipt,Path(tmp),marker)
        require(result['state']=='RESTORED_ARCHIVE_VERIFIED','remote proof not established')
    return True


def acknowledge(db,store,start,receipt,marker,root):
    current=db.execute('SELECT receipt,marker FROM cloud_hours WHERE start=?',(start,)).fetchone()
    require(current is not None,'untracked hour')
    require(current==(None,None) or current==(receipt,marker),'different proof preserved')
    verify_proof(store,start,receipt,marker,root)
    db.execute('UPDATE cloud_hours SET receipt=?,marker=? WHERE start=?',(receipt,marker,start));db.commit()


def reconcile(db,store,root):
    # Recheck original bytes, not just queue completion flags. Bounded pilot;
    # later scale with independently authenticated receipts and periodic replay.
    verified=set()
    for start,_,_,receipt,marker in rows(db):
        if receipt is not None:
            verify_proof(store,start,receipt,marker,root)
            verified.add(start)
    return verified


def due_hours(db,now,verified):
    require(now.utcoffset() is not None,'aware time required')
    data=rows(db)
    require(set(verified)=={r[0] for r in data if r[3] is not None},
            'reconcile every archived proof before scheduling')
    mature=(now.astimezone(timezone.utc)-gap.HOUR/12).replace(minute=0,second=0,microsecond=0)
    eligible=[r for r in data if r[3] is None and r[2]<=now.timestamp() and gap.utc_hour(r[0])+gap.HOUR<=mature]
    # Latest eligible hour first, then oldest due gap.
    if not eligible:return []
    latest=max(eligible,key=lambda r:r[0])
    backfill=min((r for r in eligible if r is not latest),key=lambda r:(r[2],r[0]),default=None)
    return [latest[0]]+([backfill[0]] if backfill else [])


def marker_path(generation):
    require(type(generation) is int and 1<=generation<=99999999,'generation bounds')
    return f'{PREFIX}/{generation:08d}.json'


def head(store):
    names=store.list(PREFIX)
    require(len(names)<=MAX_ROWS and all(GEN.fullmatch(n) for n in names)
            and len(set(names))==len(names),'invalid or duplicate checkpoint names')
    generations=sorted(int(n[:-5]) for n in names)
    require(generations==list(range(1,len(generations)+1)),'checkpoint chain gap')
    if not generations:return (0,None)
    generation=generations[-1];stat=store.stat(marker_path(generation))
    require(stat is not None and isinstance(stat.get('sha256'),str) and HEX.fullmatch(stat['sha256']),
            'checkpoint metadata missing')
    return generation,stat['sha256']


def checkpoint(store,db,parent,prepare=None):
    # The caller must enforce one writer for this entire operation.
    require(head(store)==parent,'stale checkpoint parent or conflicting writer')
    if parent[0]:
        load(store,parent)
    raw=archive.canonical(dict(schema='li-cloud-queue-v1',rows=rows(db)))
    h=digest(raw);put_checked(store,object_key(h),raw,MAX_STATE)
    generation=parent[0]+1
    marker=archive.canonical(dict(schema='li-cloud-checkpoint-v1',generation=generation,
        parent_sha256=parent[1],state_sha256=h,operational=False))
    anchor=(generation,digest(marker))
    # Persist exact intended successor independently BEFORE remote marker publication.
    if prepare is not None:
        put_checked(store,object_key(anchor[1]),marker,archive.MAX_META)
        prepare(parent,anchor)
    require(head(store)==parent,'checkpoint parent changed before publication')
    put_checked(store,marker_path(generation),marker,archive.MAX_META)
    require(head(store)==anchor,'checkpoint head mismatch')
    return anchor


def load(store,anchor):
    generation,h=anchor
    require(isinstance(h,str) and HEX.fullmatch(h),'explicit trusted anchor required')
    raw=readback(store,marker_path(generation),h,archive.MAX_META)
    marker=archive.strict_json(raw)
    require(marker['schema']=='li-cloud-checkpoint-v1' and marker['generation']==generation
            and marker['operational'] is False,'checkpoint identity mismatch')
    if generation==1:
        require(marker['parent_sha256'] is None,'invalid genesis')
    else:
        prev=store.stat(marker_path(generation-1))
        require(prev is not None and prev['sha256']==marker['parent_sha256'],'parent link mismatch')
        readback(store,marker_path(generation-1),marker['parent_sha256'],archive.MAX_META)
    state=archive.strict_json(readback(store,object_key(marker['state_sha256']),marker['state_sha256'],MAX_STATE))
    require(state['schema']=='li-cloud-queue-v1','queue schema')
    validate(state['rows'])
    return state['rows']


def restore_queue(store,anchor,dest):
    # Explicit anchor retained outside the remote store; never infer trust
    # from the listing alone. Restore only to a new private SQLite file.
    data=load(store,anchor)
    require(not Path(dest).is_symlink(),'unsafe restore path')
    dest=archive.private_path(dest)
    require(dest.parent.is_dir() and not dest.exists(),'new private queue path required')
    import os
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    # Keep failed evidence; caller must use a fresh path.
    db=sqlite3.connect(dest)
    try:
        init(db)
        db.executemany('INSERT INTO cloud_hours VALUES(?,?,?,?,?)',data);db.commit()
        require(rows(db)==data,'restored logical rows mismatch')
    finally:db.close()
    return dict(state='QUEUE_RESTORED_UNRECONCILED',generation=anchor[0],rows=len(data),
                operational=False,recurring_restore_verified=False)
