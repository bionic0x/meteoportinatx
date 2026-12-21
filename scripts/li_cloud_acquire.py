"""One explicitly selected mature LI hour via EUMDAC 4 OAuth2 SDK.
Owner-authorized isolated runtime only. No scheduler, storage upload or promotion.
"""
import argparse
import hashlib
from importlib.metadata import version
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

import li_gap_recovery as gap
import geo_obs_li_hourly as hourly
from geo_obs_li_archive import MAX_NATIVE as MAX_ZIP, require

COLLECTION='EO:EUM:DAT:0691'
CHUNK=256*1024
MAX_STREAM_SECONDS=180


def catalogue(raw):
    # Native scientific dependencies are loaded only for a real catalogue parse.
    from geo_obs_li_sequence import catalogue as parse
    return parse(raw)


def provider(env):
    # No CLI credentials, no token files copied from the Mac.
    require(version('eumdac')=='4.0.0','EUMDAC 4.0.0 required')
    user=env.get('EUMDAC_USER')
    pw=env.get('EUMDAC_PW')
    require(bool(user and pw),'missing EUMDAC credentials')
    import eumdac
    creds=eumdac.token.Creds(user=user,pw=pw)
    token=eumdac.token.OAuth2Token().set_credentials(creds)
    return eumdac.DataStore(token)


def verified(path,expected):
    return (not path.is_symlink() and path.is_file() and
            0<path.stat().st_size<=MAX_ZIP and
            hashlib.md5(path.read_bytes()).hexdigest()==expected)


def acquire(cat,native,store,clock=time.monotonic):
    plan=catalogue(hourly.archive.read_bounded(cat,8*1024**2))
    for row in plan['products']:
        name=row['product']
        final=native/(name+'.zip')
        if final.exists() or final.is_symlink():
            require(verified(final,row['md5']),'existing native conflict')
            continue
        product=store.get_product(collection_id=COLLECTION,product_id=name)
        with tempfile.TemporaryDirectory(prefix='.cloud-li-',dir=native) as tmp:
            stage=Path(tmp)/final.name
            start=clock();size=0;md5=hashlib.md5()
            # Cap while streaming, not just after the transfer. External job timeout
            # remains required to bound a blocked SDK call or socket read.
            with product.open() as stream, stage.open('xb') as f:
                while True:
                    require(clock()-start<=MAX_STREAM_SECONDS,'stream deadline')
                    block=stream.read(CHUNK)
                    require(clock()-start<=MAX_STREAM_SECONDS,'stream deadline')
                    if not block: break
                    size+=len(block)
                    require(size<=MAX_ZIP,'native download size cap')
                    md5.update(block);f.write(block)
                f.flush();os.fsync(f.fileno())
            require(size>0 and md5.hexdigest()==row['md5'],'catalogue MD5 mismatch')
            # Same-filesystem exclusive link: never overwrite existing bytes.
            os.link(stage,final)
            require(verified(final,row['md5']),'published native mismatch')
    return 0


def run(root,start,now,execute=False,factory=None):
    end=start+gap.HOUR
    gap.interval(start,end,now)
    root=hourly.archive.private_path(root)
    require(root.is_dir(),'existing private root required')
    plan=gap.plan(root,start,end,now,hourly.archive)
    if not execute:
        return dict(state='PREVIEW_ONLY',plan=plan,operational=False,
                    recurring_restore_verified=False)
    if plan['windows'][0]['state']=='COMPLETE_LOCAL_ARCHIVE_VERIFIED':
        return dict(state='ALREADY_COMPLETE',plan=plan,operational=False,
                    recurring_restore_verified=False)
    store=(factory or provider)(os.environ)
    report=hourly.run(root,live=True,now=end+timedelta(minutes=5),
                      download=lambda cat,native:acquire(cat,native,store))
    require((report.get('query_start'),report.get('query_end'))==
            (start.isoformat(),end.isoformat()),'interval mismatch')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--start-utc',type=gap.utc_hour,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    os.umask(0o077)
    # SDK diagnostics can include request details; only sanitized receipt states
    # are emitted. Never emit exception strings or provider response bodies.
    logging.disable(logging.CRITICAL)
    try:
        report=run(a.root,a.start_utc,datetime.now(timezone.utc),a.execute)
    except Exception as exc:
        report=dict(state='CLOUD_ACQUIRE_FAILED',error_type=type(exc).__name__,
                    operational=False,recurring_restore_verified=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state'] in ('PREVIEW_ONLY','ALREADY_COMPLETE','CAPTURE_RESTORED_COMPLETE') else 2


if __name__=='__main__':
    sys.exit(main())
