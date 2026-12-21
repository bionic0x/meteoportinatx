"""Two-stage, owner-authorized LI cloud pilot; no scheduler or promotion.

Acquire a single historical hour, publish original bytes privately, then restore
and replay in a separate runner. Only immutable digest references cross jobs.
"""
import argparse
import json
import logging
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

import li_cloud_acquire as acquisition
import li_cloud_drive_preflight as preflight
import li_cloud_store as cloud
import li_gap_recovery as gap
from archive_store import GDriveStore
from geo_obs_li_equivalence import audit

MIN_AGE=timedelta(hours=48)


def private_empty(root):
    root=cloud.archive.private_path(root)
    cloud.require(root.is_dir() and not any(root.iterdir()),'empty private root required')
    return root


def capture(root,store,start,now,acquire=acquisition.run):
    root=private_empty(root)
    gap.interval(start,start+gap.HOUR,now)
    cloud.require(now-start>=MIN_AGE,'pilot hour must be at least 48 hours old')
    hourdir=f'{cloud.PREFIX}/hours/{start:%Y/%m/%d/%H}'
    cloud.require(not store.list(hourdir),'hour already has remote markers; recover existing proof instead')
    report=acquire(root,start,now,True)
    cloud.require(report.get('state')=='CAPTURE_RESTORED_COMPLETE'
                  and report.get('acquisition_attempted') is True
                  and report.get('acquisition_exit_code')==0,
                  'complete live acquisition required')
    window=gap.plan(root,start,start+gap.HOUR,now,cloud.archive)['windows'][0]
    matches=[a for a in window['attempts'] if a.get('archive_verified')
             and a.get('receipt_sha256')==report['receipt_sha256']]
    cloud.require(len(matches)==1,'unique verified acquisition required')
    result=cloud.publish(store,root/matches[0]['capture'])
    return dict(schema='li-cloud-pilot-handoff-v1',start=start.isoformat(),
                receipt_sha256=result['receipt_sha256'],marker_sha256=result['marker_sha256'],
                snapshot_sha256=result['snapshot_sha256'],operational=False)


def verify(root,store,start,receipt_sha,marker_sha,snapshot_sha,replay=audit):
    root=private_empty(root)
    restored=cloud.restore(store,start,receipt_sha,root,marker_sha)
    cloud.require(restored['snapshot_sha256']==snapshot_sha,'independent snapshot mismatch')
    result=replay(root/restored['capture']/'snapshot.zip',snapshot_sha)
    cloud.require(result.get('archive_sha256')==snapshot_sha
                  and result.get('sequence_native_complete') is True
                  and result.get('state') in ('STRICT_REPLAY_MATCH','NUMERIC_EQUIVALENCE_ONLY'),
                  'independent replay not established')
    proof=cloud.archive.canonical(dict(schema='li-cloud-pilot-verification-v1',
        start=start,receipt_sha256=receipt_sha,marker_sha256=marker_sha,
        snapshot_sha256=snapshot_sha,replay=result,operational=False,
        recurring_restore_verified=False,ledger_eligible=False))
    h=cloud.digest(proof)
    key=f'{cloud.PREFIX}/pilot-verifications/{h}.json'
    cloud.put_checked(store,key,proof,cloud.archive.MAX_META)
    return dict(state=result['state'],verification_sha256=h,decoded_cycles=result['decoded_cycles'],
                remote_restore_verified=True,operational=False,recurring_restore_verified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--session-root',type=Path,required=True)
    p.add_argument('--start-utc',type=gap.utc_hour,required=True)
    sub=p.add_subparsers(dest='stage',required=True)
    a=sub.add_parser('capture');a.add_argument('--handoff',type=Path,required=True)
    a=sub.add_parser('verify');a.add_argument('--receipt-sha256',required=True)
    a.add_argument('--marker-sha256',required=True);a.add_argument('--snapshot-sha256',required=True)
    args=p.parse_args()
    if not args.execute:
        print(json.dumps(dict(state='PREVIEW_ONLY',operational=False)));return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        cloud.require(os.environ.get('LI_CLOUD_PILOT_APPROVED')=='yes','explicit runtime approval missing')
        session=private_empty(args.session_root)
        root=cloud.archive.private_path(args.root)
        cloud.require(session!=root and session not in root.parents and root not in session.parents,
                      'separate private session and acquisition roots required')
        store=GDriveStore(state_dir=session)
        preflight.inspect_root(store,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
        if args.stage=='capture':
            handoff=cloud.archive.private_path(args.handoff)
            cloud.require(handoff.parent.is_dir() and not handoff.exists()
                          and not handoff.is_symlink() and root not in handoff.parents,
                          'fresh private handoff path required')
            result=capture(root,store,args.start_utc,datetime.now(timezone.utc))
            with handoff.open('xb') as f:f.write(cloud.archive.canonical(result))
            print(json.dumps(dict(state='CLOUD_CAPTURE_PUBLISHED',operational=False)));return 0
        result=verify(root,store,args.start_utc.isoformat(),args.receipt_sha256,
                      args.marker_sha256,args.snapshot_sha256)
        # Public runner logs receive status only; detailed receipt stays private.
        print(json.dumps(dict(state=result['state'],decoded_cycles=result['decoded_cycles'],
                              remote_restore_verified=True,operational=False)))
        return 0 if result['state']=='STRICT_REPLAY_MATCH' else 2
    except Exception as exc:
        print(json.dumps(dict(state='CLOUD_PILOT_FAILED',error_type=type(exc).__name__,operational=False)))
        return 2


if __name__=='__main__':
    raise SystemExit(main())
