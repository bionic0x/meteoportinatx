"""Opt-in LI Drive API reconciliation. No acquisition, scheduler, or promotion."""
import argparse
import hashlib
import json
import re
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import li_gap_recovery as gap

API = 'https://www.googleapis.com/drive/v3'
UPLOAD = 'https://www.googleapis.com/upload/drive/v3/files'
FOLDER = 'application/vnd.google-apps.folder'
ID = re.compile(r'[A-Za-z0-9_-]+')
FIELDS = 'id,name,mimeType,parents,trashed,size,sha256Checksum'
TIMEOUT = (10, 30)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def safe_id(value):
    require(isinstance(value, str) and ID.fullmatch(value), 'invalid Drive ID')
    return value


class Drive:
    def __init__(self, session):
        self.session = session

    def request(self, method, url, **kwargs):
        response = self.session.request(method, url, timeout=TIMEOUT, **kwargs)
        response.raise_for_status()
        return response

    def metadata(self, file_id):
        return self.request('GET', API + '/files/' + safe_id(file_id),
                            params={'fields': FIELDS, 'supportsAllDrives': 'true'}).json()

    def find(self, parent, name):
        safe_id(parent)
        require(re.fullmatch(r'[A-Za-z0-9_.-]+', name), 'unsafe exact name')
        query = f"'{parent}' in parents and name = '{name}' and trashed = false"
        params = dict(q=query, fields='nextPageToken,files(' + FIELDS + ')',
                      pageSize=100, supportsAllDrives='true', includeItemsFromAllDrives='true')
        matches = []
        for _ in range(10):
            page = self.request('GET', API + '/files', params=params).json()
            matches.extend(page.get('files', []))
            require(len(matches) <= 1, 'ambiguous remote name; preserved')
            token = page.get('nextPageToken')
            if not token:
                return matches[0] if matches else None
            params['pageToken'] = token
        raise ValueError('remote inventory page cap')

    def make_folder(self, parent, name):
        return self.request('POST', API + '/files',
                            params={'fields': FIELDS, 'supportsAllDrives': 'true'},
                            json={'name': name, 'mimeType': FOLDER, 'parents': [safe_id(parent)]}).json()

    def upload(self, parent, name, data, mime):
        # No retry of an ambiguous create. The next invocation inventories first.
        boundary = 'li_' + uuid.uuid4().hex
        meta = json.dumps({'name': name, 'parents': [safe_id(parent)]}).encode()
        prefix = ('--'+boundary+'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n').encode()
        middle = ('\r\n--'+boundary+'\r\nContent-Type: '+mime+'\r\n\r\n').encode()
        end = ('\r\n--'+boundary+'--\r\n').encode()
        return self.request('POST', UPLOAD,
                            params={'uploadType':'multipart','fields':FIELDS,'supportsAllDrives':'true'},
                            headers={'Content-Type':'multipart/related; boundary='+boundary},
                            data=prefix+meta+middle+data+end).json()

    def read(self, file_id, cap):
        with self.request('GET', API + '/files/' + safe_id(file_id),
                          params={'alt':'media','supportsAllDrives':'true'}, stream=True) as r:
            result = bytearray()
            for chunk in r.iter_content(chunk_size=65536):
                require(len(result)+len(chunk) <= cap, 'remote byte limit')
                result.extend(chunk)
        return bytes(result)


def check_item(item, parent, name, folder=False):
    require(item['name']==name and parent in item.get('parents', []) and not item.get('trashed',False),
            'remote identity mismatch')
    require((item['mimeType']==FOLDER)==folder, 'remote type mismatch')
    return safe_id(item['id'])


def reconcile(drive, parent, capture, archive, execute=False):
    """Verify local original then remote exact bytes; never overwrite or delete."""
    parent = safe_id(parent)
    capture = Path(capture)
    require(gap.CAPTURE.fullmatch(capture.name) and not capture.is_symlink() and capture.is_dir(),
            'invalid capture directory')
    raw = archive.read_bounded(capture/'hourly-receipt.json', archive.MAX_META)
    receipt = gap.signed_receipt(raw, archive)
    require(receipt['state']=='CAPTURE_RESTORED_COMPLETE', 'not complete')
    expected = gap.verify_complete(capture, receipt, archive)
    local = archive.read_bounded(capture/'snapshot.zip', archive.MAX_TOTAL)
    require(digest(local)==expected, 'local changed')
    target = drive.metadata(parent)
    require(target['id']==parent and target['mimeType']==FOLDER and not target.get('trashed',False),
            'invalid destination')
    item = drive.find(parent, capture.name)
    report = dict(schema='li-drive-reconciliation-v1', capture=capture.name,
                  query_start=receipt['query_start'], query_end=receipt['query_end'],
                  snapshot_sha256=expected, source_receipt_sha256=receipt['receipt_sha256'],
                  destination_id=parent, files=[], operational=False, ledger_eligible=False,
                  recurring_restore_verified=False, cloud_persistence_verified=False)
    if item is None:
        if not execute:
            report['state']='MISSING_REMOTE_FOLDER'
            return report
        item = drive.make_folder(parent,capture.name)
    folder_id = check_item(item,parent,capture.name,True)
    again = drive.find(parent,capture.name)
    require(again and again['id']==folder_id,'capture folder not uniquely visible')
    report['capture_folder_id']=folder_id
    entries=[('snapshot.zip',local,'application/zip',archive.MAX_TOTAL),
             ('hourly-receipt.json',raw,'application/json',archive.MAX_META)]
    # Check every existing file before uploading anything into a preexisting folder.
    missing=[]
    for name,data,mime,cap in entries:
        found=drive.find(folder_id,name)
        if found is None:
            missing.append((name,data,mime,cap))
            continue
        file_id=check_item(found,folder_id,name)
        verify_remote(drive,file_id,data,cap)
        report['files'].append(dict(name=name,id=file_id,sha256=digest(data),state='EXISTING_VERIFIED'))
    if missing and not execute:
        report['state']='MISSING_REMOTE_FILES'
        return report
    for name,data,mime,cap in missing:
        found=drive.upload(folder_id,name,data,mime)
        file_id=check_item(found,folder_id,name)
        # Re-list: concurrent creates must not be silently treated as success.
        again=drive.find(folder_id,name)
        require(again and again['id']==file_id,'remote create not uniquely visible')
        verify_remote(drive,file_id,data,cap)
        report['files'].append(dict(name=name,id=file_id,sha256=digest(data),state='UPLOADED_VERIFIED'))
    # Read both independently once more into private temporary staging.
    with tempfile.TemporaryDirectory(prefix='li-drive-') as tmp:
        stage=Path(tmp)
        for file in report['files']:
            name=file['name']
            cap=archive.MAX_TOTAL if name=='snapshot.zip' else archive.MAX_META
            data=drive.read(file['id'],cap)
            require(digest(data)==file['sha256'],'remote changed during restore')
            (stage/name).write_bytes(data)
        restored=gap.signed_receipt(archive.read_bounded(stage/'hourly-receipt.json',archive.MAX_META),archive)
        require(restored['receipt_sha256']==receipt['receipt_sha256'] and
                gap.verify_complete(stage,restored,archive)==expected,'restored archive mismatch')
    report['state']='REMOTE_BYTE_RESTORE_VERIFIED'
    report['cloud_persistence_verified']=True
    return report


def verify_remote(drive,file_id,data,cap):
    meta=drive.metadata(file_id)
    require(not meta.get('trashed',False) and int(meta['size'])==len(data),'remote size mismatch')
    sha=meta.get('sha256Checksum')
    require(sha is None or sha==digest(data),'remote metadata hash mismatch')
    require(drive.read(file_id,cap)==data,'remote byte conflict; preserved')



def save_report(report, journal, archive, write_once, started):
    report['started_utc']=started
    report['finished_utc']=datetime.now(timezone.utc).isoformat()
    report['receipt_sha256']=archive.sha(archive.canonical(report))
    write_once(journal/(uuid.uuid4().hex+'.json'),archive.canonical(report)+b'\n')
    return report['receipt_sha256']


def sync_queue(drive, parent, root, db, archive, certify, limit=1, clock=None):
    """Explicit, bounded V2.1 queue consumer. Caller holds the V2.1 tick lock."""
    import li_tick_v21 as v21
    clock = clock or (lambda: datetime.now(timezone.utc))
    safe_id(parent)
    require(1 <= limit <= 6, 'queue limit must be 1-6')
    # Separate cloud acknowledgement table: never promote local mirror records.
    db.execute("""CREATE TABLE IF NOT EXISTS cloud_v3 (
        destination TEXT NOT NULL, start TEXT NOT NULL,
        state TEXT NOT NULL, capture TEXT, snapshot TEXT, source_receipt TEXT,
        certification TEXT NOT NULL, tries INTEGER NOT NULL, due REAL NOT NULL,
        PRIMARY KEY(destination,start))""")
    db.commit()
    keys = list(db.execute("""
        SELECT h.start, COALESCE(c.tries,0)
        FROM hours h LEFT JOIN cloud_v3 c
        ON c.start=h.start AND c.destination=?
        WHERE h.complete=1 AND (c.state IS NULL OR
        (c.state!='REMOTE_BYTE_RESTORE_VERIFIED' AND c.due<=?))
        ORDER BY h.start ASC LIMIT ?""", (parent, clock().timestamp(), limit)))
    result = dict(schema='li-drive-queue-v3', state='QUEUE_IDLE', attempts=[],
                  operational=False, ledger_eligible=False,
                  cloud_persistence_verified=False, recurring_restore_verified=False)
    for key, tries in keys:
        started = clock().isoformat()
        candidate = None
        try:
            row = v21.one(root, key, clock(), archive)
            require(row['state']==v21.COMPLETE and row['query_start']==key,
                    'queued hour not locally complete')
            candidates = sorted((a for a in row['attempts'] if a.get('archive_verified')),
                                key=lambda a:a['capture'])
            require(bool(candidates), 'no verified candidate')
            require(len({a['snapshot_sha256'] for a in candidates})==1,
                    'multiple different verified snapshots; manual selection required')
            candidate = candidates[0]
            report = reconcile(drive, parent, root/candidate['capture'], archive, True)
            require(report['state']=='REMOTE_BYTE_RESTORE_VERIFIED' and
                    report['cloud_persistence_verified'] is True and
                    report['query_start']==key and
                    report['snapshot_sha256']==candidate['snapshot_sha256'] and
                    report['source_receipt_sha256']==candidate['receipt_sha256'],
                    'queue identity or certification mismatch')
        except Exception as exc:
            report = dict(schema='li-drive-reconciliation-v1',state='UNKNOWN',
                          destination_id=parent, query_start=key,
                          error_type=type(exc).__name__, operational=False,
                          ledger_eligible=False, cloud_persistence_verified=False,
                          recurring_restore_verified=False)
        # A durable append-only certification must precede the SQLite acknowledgement.
        receipt = certify(report, started)
        require(gap.HEX.fullmatch(receipt), 'invalid certification hash')
        success = report['state']=='REMOTE_BYTE_RESTORE_VERIFIED'
        delay = 0 if success else min(21600, 900 * 2 ** min(tries,5))
        db.execute("""INSERT INTO cloud_v3 VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(destination,start) DO UPDATE SET
            state=excluded.state,capture=excluded.capture,snapshot=excluded.snapshot,
            source_receipt=excluded.source_receipt,certification=excluded.certification,
            tries=excluded.tries,due=excluded.due""",
            (parent,key,report['state'],candidate['capture'] if candidate else None,
             candidate['snapshot_sha256'] if candidate else None,
             candidate['receipt_sha256'] if candidate else None,
             receipt,tries+1,clock().timestamp()+delay))
        db.commit()
        result['attempts'].append(dict(query_start=key,state=report['state'],
                                       certification_sha256=receipt))
    if keys:
        result['state']='QUEUE_PASS' if all(
            a['state']=='REMOTE_BYTE_RESTORE_VERIFIED' for a in result['attempts']) else 'QUEUE_DEGRADED'
    return result


def sync_existing_queue(drive, parent, root, archive, certify, limit):
    import fcntl
    import sqlite3
    root=archive.private_path(root)
    dbpath=root/'li-v21-queue.sqlite3'
    lockpath=root/'tick.lock'
    require(dbpath.is_file() and not dbpath.is_symlink() and
            not lockpath.is_symlink(), 'existing private V2.1 queue required')
    with lockpath.open('a') as lock:
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        db=sqlite3.connect(dbpath)
        try:
            return sync_queue(drive,parent,root,db,archive,certify,limit)
        finally:
            db.close()



def coverage_index(rows):
    """Deduplicate immutable native products, not lightning flashes."""
    index = {}
    slots = 0
    windows = []
    for row in rows:
        item = dict(query_start=row['query_start'],query_end=row['query_end'],
                    state=row['state'],products=sorted(row.get('products', {})))
        windows.append(item)
        for product, sha in row.get('products', {}).items():
            require(gap.HEX.fullmatch(sha), 'invalid native SHA256')
            hashes = index.setdefault(product,{})
            hashes.setdefault(sha,[]).append(row['query_start'])
            slots += 1
    conflicts = sorted(p for p, hashes in index.items() if len(hashes)!=1)
    conflict_set = set(conflicts)
    for window in windows:
        if conflict_set.intersection(window['products']):
            window['state']='UNKNOWN_PRODUCT_CONFLICT'
    covered=sum(w['state']=='COVERED_NATIVE_ARCHIVE' for w in windows)
    return dict(schema='li-native-coverage-v3', windows=windows,
                expected_hours=len(windows),covered_hours=covered,
                unknown_hours=len(windows)-covered,
                archive_hour_coverage=covered/len(windows) if windows else None,
                native_product_slots=slots,
                unique_nonconflicting_products=len(index)-len(conflicts),
                exact_overlap_slots=slots-sum(len(hashes) for hashes in index.values()),
                conflicting_products=[dict(product=p, variants=index[p]) for p in conflicts],
                inventory=index, state='COVERAGE_DIAGNOSTIC_ONLY',
                flash_deduplication_verified=False, detection_coverage_verified=False,
                cloud_persistence_verified=False, recurring_restore_verified=False,
                operational=False,ledger_eligible=False)


def coverage_plan(root, start, end, now, archive):
    root=archive.private_path(root)
    planned=gap.plan(root,start,end,now,archive)
    rows=[]
    for row in planned['windows']:
        item=dict(query_start=row['query_start'],query_end=row['query_end'],
                  state=row['state'])
        candidates=sorted((a for a in row['attempts'] if a.get('archive_verified')),
                          key=lambda a:a['capture'])
        if candidates:
            if len({a['snapshot_sha256'] for a in candidates})!=1:
                item['state']='UNKNOWN_MULTIPLE_SNAPSHOTS'
            else:
                selected=candidates[0]
                try:
                    require(gap.CAPTURE.fullmatch(selected['capture']), 'capture identity')
                    checked=archive.verify(root/selected['capture']/'snapshot.zip')
                    manifest=checked['manifest']
                    require(checked['archive_sha256']==selected['snapshot_sha256'] and
                            manifest['sequence_native_complete'] is True, 'archive changed')
                    products={name[7:-4]:meta['sha256']
                              for name,meta in manifest['files'].items()
                              if name.startswith('native/') and name.endswith('.zip')}
                    require(len(products)==manifest['decoded_cycles']==manifest['catalogue_cycles'] and
                            all(archive.PRODUCT.fullmatch(p) for p in products), 'native product inventory')
                    item.update(state='COVERED_NATIVE_ARCHIVE',products=products)
                except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile) as exc:
                    item.update(state='UNKNOWN_ARCHIVE_CHANGED',error_type=type(exc).__name__)
        rows.append(item)
    return coverage_index(rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner',type=Path,required=True)
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--capture',type=Path)
    target.add_argument('--queue-root',type=Path,help='existing private V2.1 root; manual only')
    target.add_argument('--coverage-root',type=Path,help='offline native archive coverage')
    parser.add_argument('--coverage-start',type=gap.utc_hour)
    parser.add_argument('--coverage-end',type=gap.utc_hour)
    parser.add_argument('--queue-limit',type=int,default=1,choices=range(1,7))
    parser.add_argument('--folder-id')
    parser.add_argument('--credentials-file',type=Path,help='explicit owner-private OAuth file; default ADC')
    parser.add_argument('--archive-env',action='store_true',help='existing archive_store drive.file identity, read-only only')
    parser.add_argument('--journal',type=Path,required=True,help='existing private local directory')
    parser.add_argument('--execute',action='store_true',help='allow creating missing remote objects')
    args=parser.parse_args()
    if args.coverage_root is not None:
        if args.execute or not args.coverage_start or not args.coverage_end or args.folder_id or args.credentials_file or args.archive_env:
            parser.error('coverage requires paired dates, no folder ID or execute')
    elif not args.folder_id or args.coverage_start or args.coverage_end:
        parser.error('Drive modes require folder ID; coverage dates only for coverage')
    if args.archive_env and (args.execute or args.credentials_file or args.queue_root is not None):
        parser.error('archive-env permits single-capture read-only reconciliation only')
    if args.queue_root is not None and not args.execute:
        parser.error('queue sync requires explicit --execute')
    runner=args.runner.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    from geo_obs_li_hourly import write_once
    journal=archive.private_path(args.journal)
    require(journal.is_dir() and not args.journal.is_symlink(),'private journal required')
    started=datetime.now(timezone.utc).isoformat()
    if args.coverage_root is not None:
        report=coverage_plan(args.coverage_root.expanduser(),args.coverage_start,args.coverage_end,
                             datetime.now(timezone.utc),archive)
        save_report(report,journal,archive,write_once,started)
        print(json.dumps(report,indent=2,allow_nan=False))
        return 0
    # User-provisioned OAuth credentials or existing ADC; never log tokens.
    scope='https://www.googleapis.com/auth/drive' if args.execute else 'https://www.googleapis.com/auth/drive.readonly'
    try:
        if args.archive_env:
            import os
            from requests import Session
            from archive_store import GDriveStore
            from li_v3_archive_auth import ArchiveReadSession, archive_root
            require(args.folder_id==archive_root(os.environ),'archive root mismatch')
            with Session() as session:
                report=reconcile(Drive(ArchiveReadSession(GDriveStore(),session)),args.folder_id,
                                 args.capture.expanduser(),archive,False)
            if report['state'] in ('MISSING_REMOTE_FOLDER','MISSING_REMOTE_FILES'):
                report['state']='UNKNOWN_NOT_VISIBLE_OR_MISSING'
            report['visibility']='APP_VISIBLE_ONLY'
        else:
            from google.auth.transport.requests import AuthorizedSession
            from li_v3_oauth import load_credentials
            credentials=load_credentials(args.credentials_file,scope)
            with AuthorizedSession(credentials) as session:
                if args.queue_root is not None:
                    def certify(report, started):
                        return save_report(report,journal,archive,write_once,started)
                    report=sync_existing_queue(Drive(session),args.folder_id,args.queue_root.expanduser(),
                                               archive,certify,args.queue_limit)
                else:
                    report=reconcile(Drive(session),args.folder_id,args.capture.expanduser(),archive,args.execute)
    except Exception as exc:
        # HTTP errors can include sensitive URLs or credentials; only type is retained.
        report=dict(schema='li-drive-reconciliation-v1',state='UNKNOWN',error_type=type(exc).__name__,
                    operational=False,ledger_eligible=False,cloud_persistence_verified=False,recurring_restore_verified=False)
    save_report(report,journal,archive,write_once,started)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state'] in ('REMOTE_BYTE_RESTORE_VERIFIED','QUEUE_PASS','QUEUE_IDLE') else 2


if __name__=='__main__':
    raise SystemExit(main())
