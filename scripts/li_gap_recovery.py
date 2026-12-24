"""Audit and recover ONE explicitly selected, mature UTC LI hour.
Uses the existing local candidate and lock; no scheduler changes or deletion.
"""
import argparse
import json
import re
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOUR = timedelta(hours=1)
CAPTURE = re.compile(r'capture-[0-9a-f]{32}')
HEX = re.compile(r'[0-9a-f]{64}')


def utc_hour(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if t.utcoffset() != timedelta(0) or t.minute or t.second or t.microsecond:
        raise ValueError('UTC hour boundary required')
    return t


def interval(start, end, now):
    if now.utcoffset() is None:
        raise ValueError('aware current time required')
    mature = (now.astimezone(timezone.utc)-timedelta(minutes=5)).replace(minute=0, second=0, microsecond=0)
    if not start < end <= mature or (end-start) > 24*HOUR:
        raise ValueError('1-24 closed mature UTC hours required')
    return [start+i*HOUR for i in range((end-start)//HOUR)]


def signed_receipt(raw, archive):
    r = archive.strict_json(raw)
    b = dict(r); given = b.pop('receipt_sha256')
    archive.require(given == archive.sha(archive.canonical(b)), 'attempt hash mismatch')
    archive.require(r['schema'] == 'li-hourly-attempt-v1' and r['operational'] is False
                    and r['ledger_eligible'] is False, 'attempt schema or promotion')
    return r


def verify_complete(folder, r, archive):
    z = folder/'snapshot.zip'
    info = archive.verify(z)
    m = info['manifest']
    archive.require(info['archive_sha256'] == r['snapshot_sha256'] and
                    m['replay_receipt_sha256'] == r['replay_receipt_sha256'] and
                    m['sequence_native_complete'] is True and
                    r['sequence_native_complete'] is True and
                    m['decoded_cycles'] == r['decoded_cycles'] == r['catalogue_cycles'] == m['catalogue_cycles'],
                    'snapshot/attempt disagreement')
    with zipfile.ZipFile(z) as f:
        rep = archive.strict_json(f.read('replay.json'))
    archive.require(rep['query_start'] == r['query_start'] and rep['query_end'] == r['query_end']
                    and rep['catalogue_sha256'] == r['catalogue_sha256']
                    and rep['catalogue_contiguous'] is True and rep['catalogue_query_covered'] is True,
                    'scientific interval mismatch')
    # This verifies the archived bytes and metadata, not a fresh provider replay.
    return info['archive_sha256']


def plan(root, start, end, now, archive):
    root = archive.private_path(root)
    archive.require(root.is_dir(), 'private root unavailable')
    slots = {h.isoformat(): dict(query_start=h.isoformat(), query_end=(h+HOUR).isoformat(),
                               state='MISSING_NO_RECEIPT', attempts=[]) for h in interval(start,end,now)}
    rejected = []
    for i, folder in enumerate(sorted(root.glob('capture-*'))):
        if i >= 20000:
            raise ValueError('capture inventory cap exceeded')
        if not CAPTURE.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        j = folder/'hourly-receipt.json'
        if not j.exists():
            rejected.append(dict(capture=folder.name, reason='NO_RECEIPT'))
            continue
        try:
            r = signed_receipt(archive.read_bounded(j,archive.MAX_META),archive)
            row = slots.get(r.get('query_start'))
            if row is None:
                continue
            archive.require(r.get('query_end') == row['query_end'], 'window end mismatch')
            state = r.get('state')
            attempt = dict(capture=folder.name, state=state, decoded_cycles=r.get('decoded_cycles'),
                           receipt_sha256=r['receipt_sha256'])
            if state == 'CAPTURE_RESTORED_COMPLETE':
                try:
                    attempt['snapshot_sha256'] = verify_complete(folder,r,archive)
                    attempt['archive_verified'] = True
                except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
                    attempt.update(state='INVALID_COMPLETE_ARCHIVE', archive_verified=False, error_type=type(e).__name__)
                    rejected.append(dict(capture=folder.name, reason='INVALID_COMPLETE_ARCHIVE'))
            row['attempts'].append(attempt)
        except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as e:
            rejected.append(dict(capture=folder.name, reason=type(e).__name__))
    for row in slots.values():
        a = row['attempts']
        if any(x.get('archive_verified') for x in a): row['state']='COMPLETE_LOCAL_ARCHIVE_VERIFIED'
        elif any(x['state']=='CAPTURE_RESTORED_PARTIAL' for x in a): row['state']='PARTIAL_REPORTED'
        elif a: row['state']='UNKNOWN_OR_NO_DATA'
    return dict(schema='li-gap-plan-v1', windows=list(slots.values()), rejected=rejected,
                operational=False, recurring_restore_verified=False, cloud_persistence_verified=False)


def recover(root, chosen, now, hourly):
    interval(chosen,chosen+HOUR,now)
    # The unmodified runner computes its window from this reference time.
    # It re-queries the provider and acquires the same nonblocking hourly.lock.
    result=hourly.run(root,live=True,now=chosen+HOUR+timedelta(minutes=5))
    if (result.get('query_start'),result.get('query_end')) != (chosen.isoformat(),(chosen+HOUR).isoformat()):
        raise ValueError('unexpected recovery interval; inspect preserved receipt')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runner',type=Path,default=Path.home()/'Downloads/GEO_OBS_LI_hourly_candidate')
    p.add_argument('--root',type=Path,default=Path.home()/'MeteoPortinatx-private/LI')
    p.add_argument('--start-utc',required=True,type=utc_hour)
    p.add_argument('--end-utc',required=True,type=utc_hour)
    p.add_argument('--hour-start',type=utc_hour,help='Optional single specific hour in the inventory')
    p.add_argument('--execute',action='store_true',help='Acquire at most one incomplete hour; default is offline plan')
    a=p.parse_args(); runner=a.runner.expanduser().resolve(); root=a.root.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    now=datetime.now(timezone.utc)
    result=plan(root,a.start_utc,a.end_utc,now,archive)
    print(json.dumps(result,indent=2,allow_nan=False),flush=True)
    if not a.execute: return 0
    choices=[utc_hour(r['query_start']) for r in result['windows'] if r['state']!='COMPLETE_LOCAL_ARCHIVE_VERIFIED']
    if a.hour_start is not None:
        if not a.start_utc<=a.hour_start<a.end_utc: p.error('hour-start outside interval')
        choices=[h for h in choices if h==a.hour_start]
    if not choices:
        print('No selected gap to recover; no provider request.'); return 0
    import geo_obs_li_hourly as hourly
    try: recovered=recover(root,choices[0],now,hourly)
    except BlockingIOError:
        print('Existing LI acquisition holds lock; no recovery started.',file=sys.stderr);return 3
    print(json.dumps(recovered,indent=2,allow_nan=False))
    return 0 if recovered['state']=='CAPTURE_RESTORED_COMPLETE' else 2


if __name__=='__main__': raise SystemExit(main())
