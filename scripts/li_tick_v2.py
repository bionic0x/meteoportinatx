"""Experimental latest-first LI cycle. No install or provider requests by default."""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import li_gap_recovery as gap

COMPLETE = 'COMPLETE_LOCAL_ARCHIVE_VERIFIED'
CAPTURE_TIMEOUT = 240
GUARD = 60
MAX_MIRRORS = 6


def utc_now():
    return datetime.now(timezone.utc)


def next_tick(now):
    tick = now.replace(minute=8, second=0, microsecond=0)
    return tick if tick > now else tick+gap.HOUR


def choices(root, now, archive, hours=12):
    if not 1 <= hours <= 24:
        raise ValueError('lookback 1..24 hours')
    end = (now-timedelta(minutes=5)).replace(minute=0, second=0, microsecond=0)
    return gap.plan(root,end-hours*gap.HOUR,end,now,archive)


def latest_and_gap(plan):
    rows=plan['windows']; latest=rows[-1]
    backlog=next((x for x in rows[:-1] if x['state']!=COMPLETE),None)
    return latest, backlog


def child(runner, root, row, deadline, clock=utc_now):
    # Child and all descendants share a new session; never signal other acquisitions.
    remaining=(deadline-clock()).total_seconds()-GUARD
    if remaining < CAPTURE_TIMEOUT:
        return {'state':'DEFERRED_NEAR_NEXT_TICK'}
    cmd=[sys.executable,str(Path(__file__).with_name('li_gap_recovery.py')),
         '--runner',str(runner),'--root',str(root),'--start-utc',row['query_start'],
         '--end-utc',row['query_end'],'--execute']
    start=time.monotonic()
    p=subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        code=p.wait(timeout=CAPTURE_TIMEOUT)
        return {'state':'CHILD_EXITED','exit_code':code,'elapsed_monotonic_s':time.monotonic()-start}
    except subprocess.TimeoutExpired:
        try: os.killpg(p.pid,signal.SIGTERM)
        except ProcessLookupError: pass
        try: p.wait(timeout=5)
        except subprocess.TimeoutExpired: pass
        # A terminated parent can leave descendants, still in its private session.
        try: os.killpg(p.pid,signal.SIGKILL)
        except ProcessLookupError: pass
        p.wait()
        return {'state':'CHILD_TIMEOUT','elapsed_monotonic_s':time.monotonic()-start}


def mirror(root, dest, rows, archive):
    root=root.resolve(); dest=dest.resolve()
    if not dest.is_dir() or dest==root or root in dest.parents or dest in root.parents:
        raise ValueError('choose existing separate private Drive mount')
    results=[]
    for row in reversed(rows):
        if row['state']!=COMPLETE: continue
        for attempt in row['attempts']:
            if not attempt.get('archive_verified'): continue
            folder=root/attempt['capture']; target=dest/folder.name
            raw=archive.read_bounded(folder/'hourly-receipt.json',archive.MAX_META)
            r=gap.signed_receipt(raw,archive)
            expected=gap.verify_complete(folder,r,archive)
            data=archive.read_bounded(folder/'snapshot.zip',archive.MAX_TOTAL)
            archive.require(archive.sha(data)==expected,'source changed')
            target.mkdir(mode=0o700,exist_ok=True)
            if target.is_symlink() or not target.is_dir(): raise ValueError('unsafe destination')
            created=False
            for name,value,cap in [('snapshot.zip',data,archive.MAX_TOTAL),('hourly-receipt.json',raw,archive.MAX_META)]:
                f=target/name
                if f.is_symlink(): raise ValueError('unsafe mirror file')
                if f.exists():
                    archive.require(archive.read_bounded(f,cap)==value,'existing mirror differs; preserved')
                else:
                    with f.open('xb') as handle:
                        handle.write(value);handle.flush();os.fsync(handle.fileno())
                    created=True
            archive.require(gap.verify_complete(target,r,archive)==expected,'mirror verify failed')
            if created:
                results.append({'capture':folder.name,'sha256':expected,'state':'LOCAL_MIRROR_VERIFIED'})
            if len(results)>=MAX_MIRRORS: return results
            break # one verified capture per hour; earlier attempts remain local
    return results


def cycle(root,runner,archive,hours=12,execute=False,drive=None,clock=utc_now,acquire=child):
    now=clock(); deadline=next_tick(now); initial=choices(root,now,archive,hours)
    latest, backlog=latest_and_gap(initial)
    report={'schema':'li-autonomous-tick-v1','started_utc':now.isoformat(),'plan':initial,
            'latest_query_start':latest['query_start'],'attempts':[],'local_mirror':[],
            'operational':False,'ledger_eligible':False,'cloud_persistence_verified':False,
            'recurring_restore_verified':False,'executed':execute}
    if not execute: return report
    try:
        if latest['state']!=COMPLETE:
            report['attempts'].append({'role':'LATEST','query_start':latest['query_start'],**acquire(runner,root,latest,deadline)})
        # Re-read actual archive, not the child exit code. Never backfill ahead of a newer hour.
        after=choices(root,clock(),archive,hours); current,backlog=latest_and_gap(after)
        if current['query_start']==latest['query_start'] and current['state']==COMPLETE and backlog is not None:
            report['attempts'].append({'role':'BACKFILL','query_start':backlog['query_start'],**acquire(runner,root,backlog,deadline)})
        final=choices(root,clock(),archive,hours); current,_=latest_and_gap(final)
        report['final_plan']=final
        report['state']='LATEST_LOCAL_COMPLETE' if current['state']==COMPLETE else 'LATEST_INCOMPLETE'
        if drive is not None and (deadline-clock()).total_seconds()>GUARD:
            report['local_mirror']=mirror(root,drive,final['windows'],archive)
    except (OSError,ValueError,KeyError,TypeError) as e:
        report['state']='UNKNOWN';report['error_type']=type(e).__name__
    report['finished_utc']=clock().isoformat()
    report['receipt_sha256']=archive.sha(archive.canonical(report))
    journal=root/'tick-journal';journal.mkdir(mode=0o700,exist_ok=True)
    if journal.is_symlink(): raise ValueError('unsafe journal')
    from geo_obs_li_hourly import write_once
    write_once(journal/(uuid.uuid4().hex+'.json'),archive.canonical(report)+b'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runner',type=Path,default=Path.home()/'Downloads/GEO_OBS_LI_hourly_candidate')
    p.add_argument('--root',type=Path,default=Path.home()/'MeteoPortinatx-private/LI')
    p.add_argument('--hours',type=int,default=12)
    p.add_argument('--drive-dir',type=Path,help='explicit existing private Google Drive local folder')
    p.add_argument('--execute',action='store_true'); a=p.parse_args()
    runner=a.runner.expanduser().resolve();root=a.root.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    if a.execute:
        # A distinct supervisor lock prevents concurrent ticks; the original hourly.lock
        # remains authoritative for all individual acquisitions.
        import fcntl
        with (root/'tick.lock').open('a') as lock:
            try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: return 3
            result=cycle(root,runner,archive,a.hours,True,a.drive_dir)
    else: result=cycle(root,runner,archive,a.hours)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if not a.execute or result.get('state')=='LATEST_LOCAL_COMPLETE' else 2


if __name__=='__main__': raise SystemExit(main())
