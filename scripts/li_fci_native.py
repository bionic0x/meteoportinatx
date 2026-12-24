"""FCI selected native NetCDF preservation and independent exact pixel replay."""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import li_fci_crop as crop
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-fci-native-v1'
MAX_CHUNK=128*1024**2
MAX_TOTAL=256*1024**2
ENTRY=re.compile(r'[A-Za-z0-9_,+.-]+[.]nc')


def namespace(run_id):
    crop.name(run_id)
    return 'li-fci-native-'+run_id


def original_name(entry):
    v3.require(isinstance(entry,str) and ENTRY.fullmatch(Path(entry).name),
               'invalid FCI native entry')
    return Path(entry).name


def inventory(meta):
    selected=meta['selected']
    v3.require(0<len(selected)<=8 and len(set(selected))==len(selected),'native selection')
    names=set()
    out=[]
    for i,entry in enumerate(selected):
        basename=original_name(entry)
        v3.require(basename not in names,'duplicate native basename')
        names.add(basename)
        info=meta['downloaded'][entry]
        v3.require(type(info['bytes']) is int and 0<info['bytes']<=MAX_CHUNK and
                   re.fullmatch(r'[0-9a-f]{64}',info['sha256']),'native object cap or digest')
        out.append(dict(entry=entry,basename=basename,object='native-%03d.nc'%i,
                        bytes=info['bytes'],sha256=info['sha256']))
    v3.require(sum(x['bytes'] for x in out)<=MAX_TOTAL,'native total cap')
    return out


def checked_bytes(path,row):
    v3.require(path.is_file() and not path.is_symlink() and path.stat().st_size==row['bytes'],
               'native local object size')
    raw=path.read_bytes()
    check(raw,row)
    return raw


def check(raw,row):
    v3.require(len(raw)==row['bytes'] and hashlib.sha256(raw).hexdigest()==row['sha256'],
               'native SHA-256 mismatch')


class NativeDrive(v3.Drive):
    def __init__(self,session,root,folder_name):
        super().__init__(session)
        self.root,self.folder_name=v3.safe_id(root),folder_name
        self.folder=None

    def make_folder(self,parent,name):
        v3.require(parent==self.root and name==self.folder_name and self.folder is None,
                   'one new native namespace')
        v3.require(self.find(parent,name) is None,'existing archive preserved')
        item=super().make_folder(parent,name)
        self.folder=v3.check_item(item,parent,name,True)
        return item

    def upload(self,parent,name,data,mime):
        permitted=(name=='crop.npz' and mime=='application/octet-stream' and len(data)<=crop.MAX_CROP)
        permitted=permitted or (name=='receipt.json' and mime=='application/json' and len(data)<=trial.CAP)
        permitted=permitted or (re.fullmatch(r'native-00[0-7][.]nc',name) and
                                mime=='application/octet-stream' and len(data)<=MAX_CHUNK)
        v3.require(self.folder is not None and parent==self.folder and permitted,'native write scope')
        v3.require(self.find(parent,name) is None,'existing object preserved')
        return super().upload(parent,name,data,mime)


def put(drive,folder,name,raw,cap):
    item=drive.upload(folder,name,raw,'application/octet-stream')
    fid=v3.check_item(item,folder,name)
    v3.require(trial.verified_child(drive,folder,name)==fid,'native identity changed')
    v3.verify_remote(drive,fid,raw,cap)


def envelope(crop_doc,rows,archive):
    doc=dict(schema=SCHEMA,crop=crop_doc,native=rows,operational=False,
             native_replay_verified=False,scheduled_execution_verified=False)
    doc['receipt_sha256']=archive.sha(archive.canonical(doc))
    return doc


def validate(doc,raw,run_id,archive):
    body=dict(doc)
    supplied=body.pop('receipt_sha256')
    v3.require(set(body)=={'schema','crop','native','operational','native_replay_verified',
                          'scheduled_execution_verified'} and
               supplied==archive.sha(archive.canonical(body)) and doc['schema']==SCHEMA and
               all(doc[k] is False for k in ('operational','native_replay_verified',
                                             'scheduled_execution_verified')),'native envelope')
    crop.verify(raw,doc['crop'],run_id,archive)
    v3.require(doc['native']==inventory(doc['crop']['source']),'native manifest mismatch')
    return doc['native']


def persist(drive,root,run_id,raw,meta,directory,archive):
    crop_doc=crop.make_receipt(raw,meta,run_id,archive)
    rows=inventory(meta)
    doc=envelope(crop_doc,rows,archive)
    validate(doc,raw,run_id,archive)
    for row in rows:
        checked_bytes(directory/row['basename'],row)
    folder=v3.check_item(drive.make_folder(root,namespace(run_id)),root,namespace(run_id),True)
    v3.require(trial.verified_child(drive,root,namespace(run_id),True)==folder,'namespace mismatch')
    for row in rows:
        put(drive,folder,row['object'],checked_bytes(directory/row['basename'],row),MAX_CHUNK)
    put(drive,folder,'crop.npz',raw,crop.MAX_CROP)
    trial.publish(drive,folder,'receipt.json',archive.canonical(doc))
    return summary('FCI_SELECTED_NATIVE_PERSISTED',rows,False)


def exact_arrays(raw,arrays):
    # Compare values and NaN masks, not the NPZ container timestamp.
    with np.load(io.BytesIO(raw),allow_pickle=False) as original:
        v3.require(set(original.files)==set(arrays),'replayed fields differ')
        for key in original.files:
            a,b=original[key],arrays[key]
            v3.require(a.dtype==b.dtype and np.array_equal(a,b,equal_nan=True),
                       'native calibrated pixel replay differs')


def restore(drive,root,run_id,archive,reader=crop.source.read):
    folder=trial.verified_child(drive,root,namespace(run_id),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),crop.MAX_CROP)
    doc=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    rows=validate(doc,raw,run_id,archive)
    with tempfile.TemporaryDirectory(prefix='private-fci-native-restore-') as tmp:
        paths=[]
        for row in rows:
            data=drive.read(trial.verified_child(drive,folder,row['object']),MAX_CHUNK)
            check(data,row)
            path=Path(tmp)/row['basename']
            with path.open('xb') as f:
                f.write(data)
            paths.append(str(path))
        scene=reader(paths)
        if 'native_halo_geometry' in doc['crop']['source']:
            import li_fci_halo_select as selector
            v3.require(selector.validate_scene(scene)==doc['crop']['source']['native_halo_geometry'],
                       'native halo geometry replay differs')
        replay=crop.arrays_from_scene(scene)
        exact_arrays(raw,replay)
        v3.require(crop.summarize(replay)==doc['crop']['source']['regions'],'replay summary differs')
    return summary('FCI_SELECTED_NATIVE_INDEPENDENT_REPLAY_PASS',rows,True)


def summary(state,rows,verified):
    return dict(state=state,selected_native_chunks=len(rows),native_bytes=sum(x['bytes'] for x in rows),
                native_replay_verified=verified,operational=False,scheduled_execution_verified=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('write','restore'))
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--full-halo',action='store_true',help='require complete native halo before writing')
    a=parser.parse_args()
    if a.execute!=(a.mode=='write') or (a.full_halo and a.mode!='write'):
        parser.error('write requires execute; restore forbids execute and full-halo')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        root=archive_root(os.environ)
        store=GDriveStore()
        with Session() as session:
            if a.mode=='write':
                import eumdac
                from importlib.metadata import version
                v3.require(version('eumdac')=='4.0.0','EUMDAC version')
                collection=eumdac.DataStore(crop.source.oauth_token()).get_collection('EO:EUM:DAT:0662')
                product=crop.select_product(collection,datetime.now(timezone.utc))
                with tempfile.TemporaryDirectory(prefix='private-fci-native-') as tmp:
                    if a.full_halo:
                        import li_fci_halo_select as selector
                        raw,meta=crop.acquire(product,Path(tmp),selector.select,selector.validate_scene)
                    else:
                        raw,meta=crop.acquire(product,Path(tmp))
                    result=persist(NativeDrive(trial.CreateSession(store,session),root,namespace(a.run_id)),
                                   root,a.run_id,raw,meta,Path(tmp),archive)
            else:
                result=restore(v3.Drive(ArchiveReadSession(store,session)),root,a.run_id,archive)
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False,
                    native_replay_verified=False,scheduled_execution_verified=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
