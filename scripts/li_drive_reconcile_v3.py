"""Opt-in LI Drive API reconciliation. No acquisition, scheduler, or promotion."""
import argparse
import hashlib
import json
import re
import sys
import tempfile
import uuid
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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner',type=Path,required=True)
    parser.add_argument('--capture',type=Path,required=True)
    parser.add_argument('--folder-id',required=True)
    parser.add_argument('--journal',type=Path,required=True,help='existing private local directory')
    parser.add_argument('--execute',action='store_true',help='allow creating missing remote objects')
    args=parser.parse_args()
    runner=args.runner.expanduser().resolve()
    sys.path[:0]=[str(runner/'scripts'),str(runner/'src')]
    import geo_obs_li_archive as archive
    from geo_obs_li_hourly import write_once
    import google.auth
    from google.auth.transport.requests import AuthorizedSession
    journal=archive.private_path(args.journal)
    require(journal.is_dir() and not args.journal.is_symlink(),'private journal required')
    started=datetime.now(timezone.utc).isoformat()
    # User-provisioned Application Default Credentials only; never log tokens.
    scope='https://www.googleapis.com/auth/drive' if args.execute else 'https://www.googleapis.com/auth/drive.readonly'
    try:
        credentials,_=google.auth.default(scopes=[scope])
        with AuthorizedSession(credentials) as session:
            report=reconcile(Drive(session),args.folder_id,args.capture.expanduser(),archive,args.execute)
    except Exception as exc:
        # HTTP errors can include sensitive URLs or credentials; only type is retained.
        report=dict(schema='li-drive-reconciliation-v1',state='UNKNOWN',error_type=type(exc).__name__,
                    operational=False,ledger_eligible=False,cloud_persistence_verified=False,recurring_restore_verified=False)
    report['started_utc']=started
    report['finished_utc']=datetime.now(timezone.utc).isoformat()
    report['receipt_sha256']=archive.sha(archive.canonical(report))
    write_once(journal/(uuid.uuid4().hex+'.json'),archive.canonical(report)+b'\n')
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if report['state']=='REMOTE_BYTE_RESTORE_VERIFIED' else 2


if __name__=='__main__':
    raise SystemExit(main())
