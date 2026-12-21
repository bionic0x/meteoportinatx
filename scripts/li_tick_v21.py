"""Owner-local V2.1 candidate. Explicit execution, no scheduler install or promotion."""
import argparse
import fcntl
import json
import os
import sqlite3
import sys
import uuid
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path

import li_tick_v2 as v2
import li_gap_recovery as gap

COMPLETE = v2.COMPLETE


def preflight():
    # sys.executable must retain its virtualenv path, not resolve its symlink.
    bindir = Path(sys.executable).absolute().parent
    if sys.prefix == sys.base_prefix:
        raise ValueError('virtualenv required')
    import h5py, numpy, pyproj  # noqa: F401
    if version('eumdac') != '4.0.0':
        raise ValueError('EUMDAC 4.0.0 required')
    exe = bindir / 'eumdac'
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise ValueError('virtualenv EUMDAC executable required')
    os.environ['PATH'] = str(bindir) + os.pathsep + os.environ.get('PATH', '')


def init(db):
    db.execute('CREATE TABLE IF NOT EXISTS hours (start TEXT PRIMARY KEY, complete INTEGER NOT NULL DEFAULT 0, tries INTEGER NOT NULL DEFAULT 0, due REAL NOT NULL DEFAULT 0)')
    db.execute('CREATE TABLE IF NOT EXISTS mirrored (destination TEXT NOT NULL, start TEXT NOT NULL, capture TEXT NOT NULL, snapshot TEXT NOT NULL, PRIMARY KEY(destination,start))')
    db.commit()


def remember(db, rows):
    for row in rows:
        db.execute('INSERT OR IGNORE INTO hours(start) VALUES(?)', (row['query_start'],))
        db.execute('UPDATE hours SET complete=? WHERE start=?',
                   (int(row['state'] == COMPLETE), row['query_start']))
    db.commit()


def due_hours(db, now, latest):
    return [r[0] for r in db.execute(
        'SELECT start FROM hours WHERE complete=0 AND due<=? AND start<? ORDER BY due,start LIMIT 24',
        (now.timestamp(), latest))]


def mark_attempt(db, row, outcome, now):
    if outcome['state'] == 'DEFERRED_NEAR_NEXT_TICK':
        return
    key = row['query_start']
    tries = db.execute('SELECT tries FROM hours WHERE start=?', (key,)).fetchone()[0] + 1
    delay = min(21600, 900 * 2 ** min(tries - 1, 5))
    db.execute('UPDATE hours SET tries=?,due=? WHERE start=?', (tries, now.timestamp()+delay,key))
    db.commit()


def one(root, key, now, archive):
    h = gap.utc_hour(key)
    return gap.plan(root,h,h+gap.HOUR,now,archive)['windows'][0]


def classify(latest, attempts):
    if latest['state'] != COMPLETE:
        return 'LATEST_DEFERRED' if any(a['role']=='LATEST' and a['state']=='DEFERRED_NEAR_NEXT_TICK' for a in attempts) else 'LATEST_INCOMPLETE'
    if any(a['role']=='BACKFILL' and (a.get('exit_code')!=0 or not a.get('verified_complete')) for a in attempts):
        return 'DEGRADED'
    return 'LATEST_LOCAL_COMPLETE'


def run(root, runner, archive, db, hours, drive=None, seed=None, sync_only=False, clock=v2.utc_now, acquire=v2.child):
    now=clock()
    initial=v2.choices(root,now,archive,hours)
    remember(db,initial['windows'])
    if seed:
        remember(db,gap.plan(root,*seed,now,archive)['windows'])
    deadline=v2.next_tick(now)
    latest=initial['windows'][-1]
    report=dict(schema='li-autonomous-tick-v21',started_utc=now.isoformat(),attempts=[],local_mirror=[],
                operational=False,ledger_eligible=False,cloud_persistence_verified=False,recurring_restore_verified=False)
    if not sync_only:
        if latest['state']!=COMPLETE:
            outcome=acquire(runner,root,latest,deadline)
            report['attempts'].append(dict(role='LATEST',query_start=latest['query_start'],**outcome))
        current=v2.choices(root,clock(),archive,hours)
        remember(db,current['windows'])
        recent=current['windows'][-1]
        if recent['query_start']==latest['query_start'] and recent['state']==COMPLETE:
            for key in due_hours(db,clock(),recent['query_start']):
                row=one(root,key,clock(),archive)
                remember(db,[row])
                if row['state']==COMPLETE:
                    continue
                outcome=acquire(runner,root,row,deadline)
                mark_attempt(db,row,outcome,clock())
                verified=one(root,key,clock(),archive)
                remember(db,[verified])
                report['attempts'].append(dict(role='BACKFILL',query_start=key,verified_complete=verified['state']==COMPLETE,**outcome))
                break
    final=v2.choices(root,clock(),archive,hours)
    remember(db,final['windows'])
    report['state']='SYNC_ONLY' if sync_only else classify(final['windows'][-1],report['attempts'])
    report['complete_hours']=sum(r['state']==COMPLETE for r in final['windows'])
    report['total_hours']=len(final['windows'])
    report['pending_tracked_hours']=db.execute('SELECT count(*) FROM hours WHERE complete=0').fetchone()[0]
    if drive is not None and (sync_only or (deadline-clock()).total_seconds()>v2.GUARD):
        report['local_mirror']=sync_pending(root,drive,db,archive,clock)
        report['pending_local_mirrors']=db.execute(
            'SELECT count(*) FROM hours h WHERE complete=1 AND NOT EXISTS (SELECT 1 FROM mirrored m WHERE m.destination=? AND m.start=h.start)',
            (str(drive.resolve()),)).fetchone()[0]
    return report


def sync_pending(root, drive, db, archive, clock):
    drive=drive.resolve()
    # Persist a per-destination acknowledgement only after revalidating the
    # actual copied bytes. These acknowledgements are NOT cloud readback.
    keys=[r[0] for r in db.execute(
        'SELECT h.start FROM hours h WHERE h.complete=1 AND NOT EXISTS (SELECT 1 FROM mirrored m WHERE m.destination=? AND m.start=h.start) ORDER BY h.start LIMIT 24',
        (str(drive),))]
    rows=[one(root,key,clock(),archive) for key in keys]
    remember(db,rows)
    created=v2.mirror(root,drive,rows,archive)
    for row in rows:
        if row['state']!=COMPLETE:
            continue
        attempt=next(a for a in row['attempts'] if a.get('archive_verified'))
        target=drive/attempt['capture']
        j=target/'hourly-receipt.json'
        if not j.is_file() or not (target/'snapshot.zip').is_file():
            continue
        r=gap.signed_receipt(archive.read_bounded(j,archive.MAX_META),archive)
        expected=attempt['snapshot_sha256']
        archive.require(r['receipt_sha256']==attempt['receipt_sha256'] and
                        gap.verify_complete(target,r,archive)==expected,'local mirror acknowledgement mismatch')
        db.execute('INSERT OR REPLACE INTO mirrored(destination,start,capture,snapshot) VALUES(?,?,?,?)',
                   (str(drive),row['query_start'],attempt['capture'],expected))
    db.commit()
    return created


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runner',type=Path,default=Path.home()/'Downloads/GEO_OBS_LI_hourly_candidate')
    p.add_argument('--root',type=Path,default=Path.home()/'MeteoPortinatx-private/LI')
    p.add_argument('--hours',type=int,default=24)
    p.add_argument('--drive-dir',type=Path)
    p.add_argument('--seed-start',type=gap.utc_hour)
    p.add_argument('--seed-end',type=gap.utc_hour)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--sync-only',action='store_true')
    a=p.parse_args()
    if bool(a.seed_start)!=bool(a.seed_end) or (a.sync_only and (not a.execute or a.drive_dir is None)):
        p.error('paired seed dates; sync-only needs execute and drive-dir')
    runner=a.runner.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    from geo_obs_li_hourly import write_once
    root=archive.private_path(a.root)
    if not a.execute:
        print(json.dumps(v2.choices(root,v2.utc_now(),archive,a.hours),indent=2));return 0
    with (root/'tick.lock').open('a') as lock:
        try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({'state':'LOCK_BUSY','operational':False}));return 3
        started=v2.utc_now()
        try:
            if not a.sync_only:
                preflight()
        except (ImportError,ValueError,OSError) as exc:
            report=dict(schema='li-autonomous-tick-v21',state='FAILED_DEPENDENCY',error_type=type(exc).__name__,started_utc=started.isoformat(),operational=False,ledger_eligible=False,cloud_persistence_verified=False,recurring_restore_verified=False)
        else:
            dbpath=root/'li-v21-queue.sqlite3'
            if dbpath.is_symlink(): raise ValueError('unsafe queue')
            fd=os.open(dbpath,os.O_CREAT|os.O_RDWR,0o600);os.close(fd)
            db=sqlite3.connect(dbpath)
            try:
                init(db)
                report=run(root,runner,archive,db,a.hours,a.drive_dir,(a.seed_start,a.seed_end) if a.seed_start else None,a.sync_only)
            except (OSError,ValueError,KeyError,TypeError,sqlite3.Error) as exc:
                report=dict(schema='li-autonomous-tick-v21',state='UNKNOWN',error_type=type(exc).__name__,started_utc=started.isoformat(),operational=False,ledger_eligible=False,cloud_persistence_verified=False,recurring_restore_verified=False)
            finally: db.close()
        report['finished_utc']=v2.utc_now().isoformat()
        report['receipt_sha256']=archive.sha(archive.canonical(report))
        journal=root/'tick-journal';journal.mkdir(mode=0o700,exist_ok=True)
        if journal.is_symlink(): raise ValueError('unsafe journal')
        write_once(journal/(uuid.uuid4().hex+'.json'),archive.canonical(report)+b'\n')
        print(json.dumps(report,indent=2))
    return 0 if report['state'] in ('LATEST_LOCAL_COMPLETE','SYNC_ONLY') else 2


if __name__=='__main__': raise SystemExit(main())
