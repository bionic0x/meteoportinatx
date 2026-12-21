"""Read-only V3 punctuality and Drive authentication diagnostics."""
import argparse
import collections
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import li_gap_recovery as gap
import li_drive_reconcile_v3 as v3

SLA = timedelta(minutes=15)


def timestamp(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.utcoffset() != timedelta(0):
        raise ValueError('UTC receipt time required')
    return t


def classify(row, records, now):
    end = gap.utc_hour(row['query_end'])
    states = collections.Counter()
    valid = []
    rejected = 0
    for attempt, receipt in records:
        try:
            v3.require(receipt['receipt_sha256']==attempt['receipt_sha256'] and
                       receipt['query_start']==row['query_start'] and
                       receipt['query_end']==row['query_end'], 'attempt changed')
            started = timestamp(receipt['started_utc'])
            finished = timestamp(receipt['finished_utc'])
            v3.require(end <= started <= finished <= now, 'invalid attempt chronology')
        except (ValueError, KeyError, TypeError, AttributeError):
            rejected += 1
            continue
        states[attempt['state']] += 1
        if not attempt.get('archive_verified'):
            continue
        if attempt['state'] != 'CAPTURE_RESTORED_COMPLETE' or receipt.get('snapshot_sha256') != attempt['snapshot_sha256']:
            rejected += 1
            continue
        live = (receipt.get('mode') == 'LIVE_EXPLICIT' and
                receipt.get('acquisition_attempted') is True and
                type(receipt.get('acquisition_exit_code')) is int and
                receipt['acquisition_exit_code'] == 0)
        valid.append((finished, live, attempt['snapshot_sha256'], receipt.get('mode')))
    live_times = [x[0] for x in valid if x[1]]
    first = min((x[0] for x in valid), default=None)
    first_live = min(live_times, default=None)
    conflicts = len({x[2] for x in valid}) > 1
    if conflicts:
        state = 'UNKNOWN_CONFLICTING_SNAPSHOTS'
    elif first_live is not None:
        state = 'ON_TIME_LIVE_COMPLETE' if first_live <= end+SLA else 'LATE_LIVE_COMPLETE'
    elif valid:
        state = 'REPLAY_ONLY_COMPLETE' if all(x[3]=='LOCAL_REPLAY' for x in valid) else 'COMPLETE_UNQUALIFIED'
    elif states['CAPTURE_RESTORED_PARTIAL']:
        state = 'PARTIAL_REPORTED'
    elif rejected or records:
        state = 'UNKNOWN_ATTEMPTS'
    else:
        state = 'MISSING_NO_RECEIPT'
    return dict(query_start=row['query_start'],query_end=row['query_end'],
                state=state,attempt_states=dict(states),rejected_attempts=rejected,
                first_complete_delay_seconds=(first-end).total_seconds() if first else None,
                first_live_complete_delay_seconds=(first_live-end).total_seconds() if first_live else None,
                complete_archive_verified=bool(valid) and not conflicts,
                scheduled_execution_verified=False,remote_restore_verified=False)


def audit(root, start, end, now, archive):
    root=archive.private_path(root)
    planned=gap.plan(root,start,end,now,archive)
    windows=[]
    for row in planned['windows']:
        records=[]
        failed=0
        for attempt in row['attempts']:
            try:
                v3.require(gap.CAPTURE.fullmatch(attempt['capture']), 'capture identity')
                folder=root/attempt['capture']
                v3.require(not folder.is_symlink() and folder.is_dir(), 'unsafe capture')
                receipt=gap.signed_receipt(archive.read_bounded(folder/'hourly-receipt.json',archive.MAX_META),archive)
                records.append((attempt,receipt))
            except (ValueError, KeyError, TypeError, OSError):
                failed+=1
        window=classify(row,records,now)
        window['rejected_attempts']+=failed
        if failed:
            window.update(state='UNKNOWN_CHANGED_EVIDENCE',complete_archive_verified=False)
        windows.append(window)
    counts=collections.Counter(w['state'] for w in windows)
    return dict(schema='li-v3-punctuality-audit-v1',state='DIAGNOSTIC_ONLY',
                expected_hours=len(windows),counts=dict(counts),
                complete_hours=sum(w['complete_archive_verified'] for w in windows),
                on_time_live_hours=counts['ON_TIME_LIVE_COMPLETE'],
                deadline_minutes=15,windows=windows,rejected_inventory_count=len(planned['rejected']),
                scheduled_hours_certified=0,remote_restore_hours_certified=0,
                recurring_restore_verified=False,cloud_persistence_verified=False,
                operational=False,ledger_eligible=False)


def probe(drive, folder_id):
    """GET only: prove authorization to read the specified folder, not upload."""
    folder_id=v3.safe_id(folder_id)
    meta=drive.request('GET',v3.API+'/files/'+folder_id,
                       params={'fields':'id,mimeType,trashed,capabilities(canAddChildren,canListChildren)',
                               'supportsAllDrives':'true'}).json()
    v3.require(meta['id']==folder_id and meta['mimeType']==v3.FOLDER and
               meta.get('trashed') is False, 'invalid destination')
    caps=meta.get('capabilities',{})
    return dict(schema='li-v3-auth-probe-v1',state='AUTH_FOLDER_READ_VERIFIED',
                destination_id=folder_id,oauth_folder_read_verified=True,
                can_add_children_reported=caps.get('canAddChildren') is True,
                can_list_children_reported=caps.get('canListChildren') is True,
                direct_write_verified=False,cloud_persistence_verified=False,
                recurring_restore_verified=False,operational=False,ledger_eligible=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner',type=Path,required=True)
    parser.add_argument('--journal',type=Path,required=True)
    mode=parser.add_subparsers(dest='mode',required=True)
    a=mode.add_parser('punctuality')
    a.add_argument('--root',type=Path,required=True)
    a.add_argument('--start-utc',type=gap.utc_hour,required=True)
    a.add_argument('--end-utc',type=gap.utc_hour,required=True)
    a=mode.add_parser('auth-probe')
    a.add_argument('--folder-id',required=True)
    a.add_argument('--credentials-file',type=Path,help='explicit owner-private OAuth file; default ADC')
    a.add_argument('--force-refresh',action='store_true',help='verify token refresh before read-only probe')
    args=parser.parse_args()
    runner=args.runner.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    from geo_obs_li_hourly import write_once
    journal=archive.private_path(args.journal.expanduser())
    v3.require(journal.is_dir() and not args.journal.expanduser().is_symlink(),'private journal required')
    now=datetime.now(timezone.utc)
    if args.mode=='punctuality':
        report=audit(args.root.expanduser(),args.start_utc,args.end_utc,now,archive)
    else:
        try:
            from google.auth.transport.requests import AuthorizedSession, Request
            from li_v3_oauth import DRIVE_SCOPE, load_credentials
            credentials=load_credentials(args.credentials_file,DRIVE_SCOPE)
            if args.force_refresh:
                credentials.refresh(Request())
            with AuthorizedSession(credentials) as session:
                report=probe(v3.Drive(session),args.folder_id)
                report['refresh_verified']=bool(args.force_refresh)
        except Exception as exc:
            report=dict(schema='li-v3-auth-probe-v1',state='UNKNOWN',error_type=type(exc).__name__,
                        oauth_folder_read_verified=False,direct_write_verified=False,
                        cloud_persistence_verified=False,recurring_restore_verified=False,
                        operational=False,ledger_eligible=False)
    v3.save_report(report,journal,archive,write_once,now.isoformat())
    print(json.dumps(report,indent=2,allow_nan=False))
    return 2 if report['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
