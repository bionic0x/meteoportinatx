"""Experimental private LI transport. No acquisition, scheduler, or implicit network."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import geo_obs_li_archive as archive
import li_gap_recovery as gap
from archive_store import GDriveStore, LocalStore

PREFIX='li-cloud-v1'
HEX=re.compile(r'[0-9a-f]{64}')


def require(ok,message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def object_key(h):
    require(bool(HEX.fullmatch(h)),'invalid object digest')
    return f'{PREFIX}/objects/{h[:2]}/{h}'


def marker_key(start,h):
    t=gap.utc_hour(start)
    require(bool(HEX.fullmatch(h)),'invalid receipt digest')
    return f'{PREFIX}/hours/{t:%Y/%m/%d/%H}/{h}.json'


def readback(store,key,expected,cap):
    info=store.stat(key)
    require(info is not None and 0<int(info['size'])<=cap and info['sha256']==expected,
            'remote metadata mismatch or size cap')
    raw=store.get(key)
    require(len(raw)==int(info['size']) and digest(raw)==expected,'remote bytes mismatch')
    return raw


def put_checked(store,key,raw,cap):
    require(0<len(raw)<=cap,'payload cap')
    store.put(key,raw)
    require(readback(store,key,digest(raw),cap)==raw,'readback differs')


def publish(store,folder,prepare=None):
    folder=archive.private_path(folder)
    require(bool(gap.CAPTURE.fullmatch(folder.name)),'capture directory required')
    receipt=archive.read_bounded(folder/'hourly-receipt.json',archive.MAX_META)
    r=gap.signed_receipt(receipt,archive)
    require(r['state']=='CAPTURE_RESTORED_COMPLETE','complete capture required')
    snap=archive.read_bounded(folder/'snapshot.zip',archive.MAX_TOTAL)
    h=gap.verify_complete(folder,r,archive)
    require(digest(snap)==h,'snapshot changed')
    start=r['query_start']; end=r['query_end']
    require(gap.utc_hour(end)-gap.utc_hour(start)==gap.HOUR,'exact UTC hour required')
    rh=r['receipt_sha256']
    marker=archive.canonical(dict(schema='li-cloud-capture-v1',query_start=start,query_end=end,
        capture=folder.name,snapshot_sha256=h,receipt_bytes_sha256=digest(receipt),
        receipt_sha256=rh,decoded_cycles=r['decoded_cycles'],
        operational=False,ledger_eligible=False,recurring_restore_verified=False))
    put_checked(store,object_key(h),snap,archive.MAX_TOTAL)
    put_checked(store,object_key(digest(receipt)),receipt,archive.MAX_META)
    # Immutable commit marker last. Failed partial transfers cannot count as complete.
    key=marker_key(start,rh)
    if prepare is not None:
        hmarker=digest(marker)
        put_checked(store,object_key(hmarker),marker,archive.MAX_META)
        prepare(hmarker)
    put_checked(store,key,marker,archive.MAX_META)
    return dict(state='ARCHIVE_READBACK_VERIFIED',marker=key,marker_sha256=digest(marker),
                snapshot_sha256=h,receipt_sha256=rh,operational=False,
                recurring_restore_verified=False,scientific_replay_verified=False)


def restore(store,start,receipt_sha,dest,expected_marker):
    key=marker_key(start,receipt_sha)
    raw=readback(store,key,expected_marker,archive.MAX_META)
    m=archive.strict_json(raw)
    require(m['schema']=='li-cloud-capture-v1' and m['query_start']==gap.utc_hour(start).isoformat()
            and m['receipt_sha256']==receipt_sha and m['operational'] is False
            and m['ledger_eligible'] is False and m['recurring_restore_verified'] is False,
            'marker mismatch')
    require(bool(gap.CAPTURE.fullmatch(m['capture'])),'invalid capture name')
    dest=archive.private_path(dest)
    require(dest.is_dir(),'existing private restore root required')
    target=dest/m['capture']
    require(not target.exists() and not target.is_symlink(),'restore target exists')
    snap=readback(store,object_key(m['snapshot_sha256']),m['snapshot_sha256'],archive.MAX_TOTAL)
    rec=readback(store,object_key(m['receipt_bytes_sha256']),m['receipt_bytes_sha256'],archive.MAX_META)
    r=gap.signed_receipt(rec,archive)
    require(r['receipt_sha256']==receipt_sha and r['snapshot_sha256']==m['snapshot_sha256']
            and r['query_start']==m['query_start'] and r['query_end']==m['query_end']
            and r['decoded_cycles']==m['decoded_cycles'] and r['state']=='CAPTURE_RESTORED_COMPLETE',
            'receipt marker disagreement')
    with tempfile.TemporaryDirectory(prefix='.li-restore-',dir=dest) as tmp:
        stage=Path(tmp)/m['capture'];stage.mkdir(mode=0o700)
        for name,value in [('snapshot.zip',snap),('hourly-receipt.json',rec)]:
            with (stage/name).open('xb') as f:
                f.write(value);f.flush();os.fsync(f.fileno())
        require(gap.verify_complete(stage,r,archive)==m['snapshot_sha256'],'restored archive mismatch')
        # Single writer to private destination required.
        require(not target.exists() and not target.is_symlink(),'restore target appeared')
        stage.rename(target)
    return dict(state='RESTORED_ARCHIVE_VERIFIED',capture=m['capture'],receipt_sha256=receipt_sha,
                snapshot_sha256=m['snapshot_sha256'],operational=False,
                recurring_restore_verified=False,scientific_replay_verified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',choices=['local','gdrive'],required=True)
    p.add_argument('--store-root',type=Path)
    p.add_argument('--session-root',type=Path)
    p.add_argument('--execute',action='store_true',help='explicit private transport')
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('publish');a.add_argument('capture',type=Path)
    a=sub.add_parser('restore');a.add_argument('--start',required=True);a.add_argument('--receipt-sha256',required=True)
    a.add_argument('--marker-sha256',required=True);a.add_argument('--dest',type=Path,required=True)
    args=p.parse_args()
    if not args.execute:
        print(json.dumps(dict(state='PREVIEW_ONLY',backend=args.backend,command=args.command,operational=False)))
        return 0
    os.umask(0o077)
    try:
        if args.backend=='local':
            require(args.store_root is not None,'explicit private store root required')
            root=archive.private_path(args.store_root);require(root.is_dir(),'store root missing')
            store=LocalStore(root)
        else:
            require(args.session_root is not None,'explicit private resumable session root required')
            root=archive.private_path(args.session_root);require(root.is_dir(),'session root missing')
            store=GDriveStore(state_dir=root)
        report=publish(store,args.capture) if args.command=='publish' else restore(
            store,args.start,args.receipt_sha256,args.dest,args.marker_sha256)
    except Exception as exc:
        # Never expose credentials, provider response bodies or resumable URLs.
        print(json.dumps(dict(state='TRANSPORT_FAILED',error_type=type(exc).__name__,operational=False)))
        return 2
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
