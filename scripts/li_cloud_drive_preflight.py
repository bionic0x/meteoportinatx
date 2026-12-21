"""Explicit private Drive preflight for the LI cloud pilot; no provider acquisition."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import uuid
from datetime import datetime, timezone

from archive_store import GDriveStore
from li_cloud_store import archive, put_checked, readback, require

MIN_FREE=2_000_000_000
PREFIX='li-cloud-v1/preflight'


def inspect_root(store,expected_id):
    require(isinstance(expected_id,str) and bool(expected_id),'expected root ID required')
    # Explicit owner-supplied identity, never print the ID or provider body.
    require(store._ids['']==expected_id,'configured root differs from expected root')
    from urllib.parse import quote
    st,_,raw=store._json('GET',f'{store.API}/files/{quote(expected_id,safe="")}?fields=id,mimeType,trashed,shared,capabilities(canAddChildren)')
    require(st==200,'root inaccessible')
    info=json.loads(raw)
    require(info.get('id')==expected_id and info.get('mimeType')=='application/vnd.google-apps.folder'
            and info.get('trashed') is False and info.get('shared') is False
            and info.get('capabilities',{}).get('canAddChildren') is True,
            'root identity, privacy or write capability not established')
    q=store.quota()
    require(q is not None and type(q.get('libre_bytes')) is int
            and q['libre_bytes']>=MIN_FREE,'quota unknown or below minimum')
    return q['libre_bytes']


def run(factory,expected_id,write_probe=False):
    first=factory()
    free=inspect_root(first,expected_id)
    report=dict(schema='li-cloud-drive-preflight-v1',state='ROOT_QUOTA_VERIFIED',
                root_identity_verified=True,private_root_verified=True,free_bytes=free,
                independent_readback_verified=False,operational=False,
                recurring_restore_verified=False)
    if not write_probe:
        return report
    probe=uuid.uuid4().hex
    # Synthetic test only; no observations, paths or credentials.
    payload=archive.canonical(dict(schema='li-cloud-probe-v1',probe=probe,
                                  utc=datetime.now(timezone.utc).isoformat()))
    h=hashlib.sha256(payload).hexdigest()
    key=f'{PREFIX}/{probe}.json'
    require(first.stat(key) is None,'unexpected probe collision')
    put_checked(first,key,payload,archive.MAX_META)
    # Fresh OAuth client and independent lookup, no cached folder IDs.
    second=factory()
    inspect_root(second,expected_id)
    require(readback(second,key,h,archive.MAX_META)==payload,'independent probe mismatch')
    report.update(state='DRIVE_PROBE_READBACK_VERIFIED',probe_sha256=h,probe_id=probe,
                  independent_readback_verified=True)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--write-probe',action='store_true')
    p.add_argument('--session-root',type=Path)
    a=p.parse_args()
    if not a.execute:
        print(json.dumps(dict(state='PREVIEW_ONLY',operational=False)))
        return 0
    os.umask(0o077)
    try:
        require(a.session_root is not None,'private session root required')
        root=archive.private_path(a.session_root)
        require(root.is_dir(),'session root missing')
        with tempfile.TemporaryDirectory(prefix='li-drive-preflight-',dir=root) as tmp:
            report=run(lambda:GDriveStore(state_dir=Path(tmp)),
                       os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'),a.write_probe)
    except Exception as exc:
        report=dict(state='DRIVE_PREFLIGHT_FAILED',error_type=type(exc).__name__,
                    operational=False,recurring_restore_verified=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state'] in ('ROOT_QUOTA_VERIFIED','DRIVE_PROBE_READBACK_VERIFIED') else 2


if __name__=='__main__':
    raise SystemExit(main())
