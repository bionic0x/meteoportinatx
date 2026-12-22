"""Offline latest-first worker planning, with bounded outage recovery.

No provider requests, scheduler installation, remote writes or distributed lock.
The caller supplies the explicit cutover epoch and reconciled archive evidence.
"""
from datetime import timedelta, timezone

import li_cloud_queue as queue
import li_gap_recovery as gap
from li_cloud_store import require


def discover(db,epoch,now):
    require(now.utcoffset() is not None,'aware clock required')
    require(epoch.utcoffset()==timedelta(0) and epoch.minute==epoch.second==epoch.microsecond==0,
            'UTC cutover hour required')
    mature=(now.astimezone(timezone.utc)-timedelta(minutes=5)).replace(minute=0,second=0,microsecond=0)
    require(epoch<mature,'no mature hour since cutover')
    count=int((mature-epoch)//gap.HOUR)
    require(count<=queue.MAX_ROWS,'outage inventory cap; explicit migration required')
    existing={row[0] for row in queue.rows(db)}
    expected=[(epoch+i*gap.HOUR).isoformat() for i in range(count)]
    require(len(existing.union(expected))<=queue.MAX_ROWS,'combined queue cap')
    missing=[(key,) for key in expected if key not in existing]
    with db:
        db.executemany('INSERT OR IGNORE INTO cloud_hours(start) VALUES(?)',missing)
    return dict(latest=expected[-1],discovered=len(missing),tracked_since_cutover=count)


def plan(db,epoch,now,verified):
    # No mutation before reconciliation evidence is checked.
    original=queue.rows(db)
    require(set(verified)=={row[0] for row in original if row[3] is not None},
            'reconcile every archived proof before planning')
    info=discover(db,epoch,now)
    latest=info['latest']
    data={row[0]:row for row in queue.rows(db)}
    row=data[latest]
    report=dict(info,latest_action=None,backfill_candidate=None,backfill_requires_latest_verified=True,
                operational=False,recurring_restore_verified=False)
    if row[3] is not None:
        report['latest_action']='VERIFIED'
    elif row[2]>now.timestamp():
        report['latest_action']='WAIT_BACKOFF'
        return report
    else:
        report['latest_action']='ACQUIRE_LATEST'
    eligible=[r for r in data.values() if r[0]<latest and r[3] is None and r[2]<=now.timestamp()]
    if eligible:
        report['backfill_candidate']=min(eligible,key=lambda r:(r[2],r[0]))[0]
    return report


def authorize_backfill(db,epoch,now,prior,verified):
    # Call after capture, remote publication and fresh reconciliation. If time
    # advanced into a new mature hour, abandon this old plan.
    current=plan(db,epoch,now,verified)
    if current['latest']!=prior['latest'] or current['latest_action']!='VERIFIED':
        return None
    candidate=prior.get('backfill_candidate')
    if not candidate or current['backfill_candidate']!=candidate:
        return None
    return candidate
