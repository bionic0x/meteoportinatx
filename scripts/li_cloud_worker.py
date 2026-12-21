"""Experimental single-writer cloud cycle. No automatic scheduler or deployment.

Caller owns the exclusive runtime, supplies a trusted checkpoint anchor,
and retains each new anchor independently before another cycle is allowed.
"""
import tempfile
from pathlib import Path

import li_cloud_acquire as acquisition
import li_cloud_queue as queue
import li_cloud_store as cloud
import li_cloud_worker_plan as planner
import li_gap_recovery as gap


def acquire_one(store,root,start,now,acquire=acquisition.run):
    hour=gap.utc_hour(start)
    gap.interval(hour,hour+gap.HOUR,now)
    prefix=f'{cloud.PREFIX}/hours/{hour:%Y/%m/%d/%H}'
    # A previous interrupted publication may already have committed.
    # Do not silently reacquire or trust an unanchored remote listing.
    cloud.require(not store.list(prefix),'existing hour marker needs explicit proof recovery')
    # Retain all attempts, including partial data and failed uploads, on private disk.
    private=Path(tempfile.mkdtemp(prefix='worker-hour-',dir=root))
    report=acquire(private,hour,now,True)
    if report.get('state')!='CAPTURE_RESTORED_COMPLETE':
        return None
    cloud.require(report.get('acquisition_attempted') is True
                  and report.get('acquisition_exit_code')==0,'successful acquisition required')
    window=gap.plan(private,hour,hour+gap.HOUR,now,cloud.archive)['windows'][0]
    matches=[a for a in window['attempts'] if a.get('archive_verified')
             and a.get('receipt_sha256')==report['receipt_sha256']]
    cloud.require(len(matches)==1,'unique verified capture required')
    result=cloud.publish(store,private/matches[0]['capture'])
    return result['receipt_sha256'],result['marker_sha256']


def tick(db,store,root,epoch,anchor,clock,persist_anchor,acquire=acquire_one,prepare_anchor=None):
    root=cloud.archive.private_path(root)
    cloud.require(root.is_dir(),'private scratch required')
    cloud.require(queue.head(store)==anchor,'stale or absent trusted anchor')
    if anchor[0]:
        cloud.require(queue.load(store,anchor)==queue.rows(db),'local queue differs from trusted checkpoint')
    else:
        cloud.require(not queue.rows(db),'genesis requires empty queue')
    verified=queue.reconcile(db,store,root)
    now=clock()
    plan=planner.plan(db,epoch,now,verified)
    attempts=[]

    def commit():
        nonlocal anchor
        anchor=queue.checkpoint(store,db,anchor,prepare=prepare_anchor)
        # Fail closed if independent anchor persistence fails.
        persist_anchor(anchor)

    def one(start,role):
        result=acquire(store,root,start,clock())
        if result is None:
            queue.fail(db,start,clock())
            attempts.append(dict(start=start,role=role,state='INCOMPLETE'))
            commit()
            return False
        receipt,marker=result
        queue.acknowledge(db,store,start,receipt,marker,root)
        verified.add(start)
        attempts.append(dict(start=start,role=role,state='ARCHIVE_VERIFIED'))
        commit()
        return True

    # Preserve discovered hours before any network acquisition.
    if plan['discovered']:
        commit()
    latest=plan['latest']
    if plan['latest_action']=='ACQUIRE_LATEST':
        if planner.plan(db,epoch,clock(),verified)['latest']!=latest:
            commit()
            return dict(state='REPLAN_REQUIRED',anchor=anchor,attempts=attempts,operational=False)
        if not one(latest,'LATEST'):
            return dict(state='LATEST_INCOMPLETE',anchor=anchor,attempts=attempts,operational=False)
    elif plan['latest_action']!='VERIFIED':
        return dict(state='LATEST_BACKOFF',anchor=anchor,attempts=attempts,operational=False)

    # The latest must still be verified, and no new mature hour may have appeared.
    candidate=planner.authorize_backfill(db,epoch,clock(),plan,verified)
    if candidate is not None:
        if not one(candidate,'BACKFILL'):
            return dict(state='BACKFILL_INCOMPLETE',anchor=anchor,attempts=attempts,operational=False)
    # Planner can discover new rows at rollover; preserve them even if no work started.
    if queue.load(store,anchor)!=queue.rows(db):
        commit()
    return dict(state='CYCLE_COMPLETE',anchor=anchor,attempts=attempts,
                operational=False,recurring_restore_verified=False)
