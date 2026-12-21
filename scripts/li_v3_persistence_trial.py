"""One explicitly selected private Drive validation namespace; no overwrite/delete."""
import argparse
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

import li_drive_reconcile_v3 as v3
import li_gap_recovery as gap
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA = 'li-v3-persistence-trial-v1'
CAP = 65536
MAX_SOURCE_CANDIDATES = 6


def trial_name(run_id):
    v3.require(isinstance(run_id,str) and re.fullmatch(r'[0-9]{1,20}',run_id),
               'numeric run ID required')
    return 'li-v3-validation-'+run_id


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def canary(run_id):
    return canonical(dict(schema=SCHEMA,run_id=run_id,synthetic=True,
                          purpose='private byte transport only'))


class CreateSession(ArchiveReadSession):
    """GET plus create-only exact endpoints; never follow redirects."""

    def request(self,method,url,**kwargs):
        if method=='GET':
            return super().request(method,url,**kwargs)
        v3.require(method=='POST' and url in (v3.API+'/files',v3.UPLOAD)
                   and urlsplit(url).scheme=='https','restricted create endpoint')
        headers=dict(kwargs.pop('headers',{}))
        v3.require(set(headers)<= {'Content-Type'},'unexpected caller headers')
        response=self.session.request(method,url,headers={**headers,**self.store._auth()},
                                      allow_redirects=False,**kwargs)
        if 300<=response.status_code<400:
            response.close()
            raise ValueError('Drive redirect rejected')
        return response


class NewNamespace(v3.Drive):
    """Writes are restricted to one new root child and its own new capture."""

    def __init__(self,session,root,name):
        super().__init__(session)
        self.root=v3.safe_id(root)
        self.name=name
        self.namespace=None
        self.children=set()

    def make_folder(self,parent,name):
        if self.namespace is None:
            v3.require(parent==self.root and name==self.name,'namespace mismatch')
            v3.require(self.find(parent,name) is None,'existing trial preserved')
            item=super().make_folder(parent,name)
            self.namespace=v3.check_item(item,parent,name,True)
        else:
            v3.require(parent==self.namespace and gap.CAPTURE.fullmatch(name)
                       and not self.children,'one new capture only')
            v3.require(self.find(parent,name) is None,'existing capture preserved')
            item=super().make_folder(parent,name)
            self.children.add(v3.check_item(item,parent,name,True))
        return item

    def upload(self,parent,name,data,mime):
        permitted=(parent==self.namespace and name in ('canary.json','trial.json') and
                   mime=='application/json' and len(data)<=CAP)
        permitted=permitted or (parent in self.children and
                   (name,mime) in (('snapshot.zip','application/zip'),
                                   ('hourly-receipt.json','application/json')))
        v3.require(permitted,'write outside new trial namespace')
        v3.require(self.find(parent,name) is None,'existing object preserved')
        return super().upload(parent,name,data,mime)


def verified_child(drive,parent,name,folder=False):
    item=drive.find(parent,name)
    v3.require(item is not None,'expected object not visible')
    file_id=v3.check_item(item,parent,name,folder)
    current=drive.metadata(file_id)
    v3.require(v3.check_item(current,parent,name,folder)==file_id,'remote identity changed')
    return file_id


def publish(drive,parent,name,data):
    item=drive.upload(parent,name,data,'application/json')
    file_id=v3.check_item(item,parent,name)
    v3.require(verified_child(drive,parent,name)==file_id,'object not uniquely visible')
    v3.verify_remote(drive,file_id,data,CAP)


def stage_capture(drive,root,name,stage,archive):
    v3.require(gap.CAPTURE.fullmatch(name),'capture identity')
    folder_id=verified_child(drive,root,name,True)
    local=stage/name
    local.mkdir(mode=0o700)
    for filename,cap in (('snapshot.zip',archive.MAX_TOTAL),('hourly-receipt.json',archive.MAX_META)):
        file_id=verified_child(drive,folder_id,filename)
        data=drive.read(file_id,cap)
        (local/filename).write_bytes(data)
    receipt=gap.signed_receipt(archive.read_bounded(local/'hourly-receipt.json',archive.MAX_META),archive)
    v3.require(receipt['state']=='CAPTURE_RESTORED_COMPLETE','source incomplete')
    gap.verify_complete(local,receipt,archive)
    return local


def select_source(drive,root,stage,archive):
    params=dict(q=f"'{v3.safe_id(root)}' in parents and name contains 'capture-' and trashed = false",
                fields='nextPageToken,incompleteSearch,files('+v3.FIELDS+')',
                pageSize=100,orderBy='name',supportsAllDrives='true',includeItemsFromAllDrives='true')
    page=drive.request('GET',v3.API+'/files',params=params).json()
    names=sorted({x['name'] for x in page.get('files',[])
                  if x.get('mimeType')==v3.FOLDER and gap.CAPTURE.fullmatch(x.get('name',''))})
    tried=0
    for name in names[:MAX_SOURCE_CANDIDATES]:
        tried+=1
        try:
            return stage_capture(drive,root,name,stage,archive),tried,'VERIFIED_SOURCE'
        except (ValueError,KeyError,TypeError,OSError,zipfile.BadZipFile):
            continue
    limited=bool(page.get('nextPageToken') or page.get('incompleteSearch') or
                 len(names)>MAX_SOURCE_CANDIDATES)
    state='BOUNDED_SEARCH_NO_VERIFIED_SOURCE' if limited or tried else 'NO_VISIBLE_CAPTURE'
    return None,tried,state


def write_trial(drive,root,run_id,archive):
    name=trial_name(run_id)
    target=drive.metadata(root)
    v3.require(target['id']==root and target['mimeType']==v3.FOLDER and
               target.get('trashed') is False,'invalid archive root')
    with tempfile.TemporaryDirectory(prefix='li-v3-source-') as tmp:
        source,tried,state=select_source(drive,root,Path(tmp),archive)
        item=drive.make_folder(root,name)
        namespace=v3.check_item(item,root,name,True)
        v3.require(verified_child(drive,root,name,True)==namespace,'namespace not unique')
        publish(drive,namespace,'canary.json',canary(run_id))
        if source is not None:
            report=v3.reconcile(drive,namespace,source,archive,True)
            v3.require(report['state']=='REMOTE_BYTE_RESTORE_VERIFIED' and
                       len(report['files'])==2 and all(f['state']=='UPLOADED_VERIFIED'
                           for f in report['files']),'real copy not certified')
        marker=dict(schema=SCHEMA,run_id=run_id,source=source.name if source else None)
        publish(drive,namespace,'trial.json',canonical(marker))
    return dict(schema=SCHEMA,state='TRIAL_WRITE_VERIFIED',synthetic_canary_written=True,
                source_state=state,source_candidates_examined=tried,
                real_capture_written=source is not None,files_written=4 if source else 2,
                independent_process_restore_verified=False,operational=False,
                recurring_restore_verified=False,ledger_eligible=False)


def restore_trial(drive,root,run_id,archive):
    namespace=verified_child(drive,root,trial_name(run_id),True)
    marker_id=verified_child(drive,namespace,'trial.json')
    marker=archive.strict_json(drive.read(marker_id,CAP))
    v3.require(set(marker)=={'schema','run_id','source'} and marker['schema']==SCHEMA and
               marker['run_id']==run_id,'trial marker mismatch')
    v3.verify_remote(drive,verified_child(drive,namespace,'canary.json'),canary(run_id),CAP)
    real=marker['source'] is not None
    if real:
        with tempfile.TemporaryDirectory(prefix='li-v3-independent-') as tmp:
            source=stage_capture(drive,root,marker['source'],Path(tmp),archive)
            report=v3.reconcile(drive,namespace,source,archive,False)
            v3.require(report['state']=='REMOTE_BYTE_RESTORE_VERIFIED' and
                       len(report['files'])==2 and all(f['state']=='EXISTING_VERIFIED'
                           for f in report['files']),'real independent restore failed')
    return dict(schema=SCHEMA,state='INDEPENDENT_TRIAL_RESTORE_VERIFIED',
                synthetic_canary_restore_verified=True,real_capture_restore_verified=real,
                files_verified=4 if real else 2,operational=False,
                recurring_restore_verified=False,ledger_eligible=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('write','restore'))
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--execute',action='store_true',help='allow one new private namespace')
    args=parser.parse_args()
    if args.execute!=(args.mode=='write'):
        parser.error('write requires --execute; restore forbids it')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        root=archive_root(os.environ)
        store=GDriveStore()
        with Session() as session:
            if args.mode=='write':
                drive=NewNamespace(CreateSession(store,session),root,trial_name(args.run_id))
                report=write_trial(drive,root,args.run_id,archive)
            else:
                drive=v3.Drive(ArchiveReadSession(store,session))
                report=restore_trial(drive,root,args.run_id,archive)
    except Exception as exc:
        # Never disclose private IDs, hashes, tokens, file contents or provider bodies.
        report=dict(schema=SCHEMA,state='UNKNOWN',error_type=type(exc).__name__,
                    operational=False,recurring_restore_verified=False,ledger_eligible=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 2 if report['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
