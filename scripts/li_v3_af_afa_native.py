"""One bounded native AF/AFA pair, private immutable pilot. No exposure inference."""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
import li_v3_sparse_accumulation as sparse
from li_v3_archive_auth import ArchiveReadSession, archive_root
from archive_store import GDriveStore

COLLECTIONS={'AF':'EO:EUM:DAT:0686','AFA':'EO:EUM:DAT:0687'}
CAP=64*1024**2
MAX_MEMBERS=64
MAX_PRODUCTS=12
SCHEMA='li-af-afa-native-pilot-v1'
TARGET=datetime(2026,12,21,13,tzinfo=timezone.utc)


def name(run_id):
    v3.require(isinstance(run_id,str) and re.fullmatch(r'[0-9]{1,20}',run_id),'run identity')
    return 'li-af-afa-validation-'+run_id


def utc(t):
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def select_pair(collections,target):
    inventory={}
    for kind in COLLECTIONS:
        found={}
        for i,p in enumerate(collections[kind].search(dtstart=target-timedelta(minutes=40),dtend=target)):
            v3.require(i<MAX_PRODUCTS,'catalogue cap')
            a,b=utc(p.sensing_start),utc(p.sensing_end)
            if a<b<=target and target-b<=timedelta(minutes=10):
                v3.require((a,b) not in found,'ambiguous product support')
                found[a,b]=p
        inventory[kind]=found
    common=set(inventory['AF'])&set(inventory['AFA'])
    v3.require(bool(common),'no matched pair at target')
    window=max(common,key=lambda t:(t[1],t[0]))
    return {k:inventory[k][window] for k in COLLECTIONS},window


def download(product):
    raw=bytearray()
    with product.open() as source:
        while chunk:=source.read(65536):
            v3.require(len(raw)+len(chunk)<=CAP,'native byte cap')
            raw.extend(chunk)
    v3.require(bool(raw),'empty native product')
    return bytes(raw)


def inspect(raw,kind):
    """Report transport integrity separately from candidate decoder compatibility."""
    v3.require(0<len(raw)<=CAP,'native byte cap')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        v3.require(0<len(infos)<=MAX_MEMBERS and len({i.filename for i in infos})==len(infos)
                   and sum(i.file_size for i in infos)<=2*CAP and z.testzip() is None,'ZIP inventory/CRC')
        members=[i for i in infos if not i.is_dir() and i.filename.endswith('.nc')]
        v3.require(bool(members),'no native NetCDF members')
        rows=[]
        with tempfile.TemporaryDirectory(prefix='private-li-sparse-') as tmp:
            for i,member in enumerate(members):
                data=z.read(member)
                digest=hashlib.sha256(data).hexdigest()
                path=Path(tmp)/f'member-{i}.nc'
                path.write_bytes(data)
                row=dict(member=member.filename,bytes=len(data),sha256=digest)
                try:
                    r=sparse.audit(path,digest,kind)
                    row.update(state='CANDIDATE_SCHEMA_PASS',window_count=r['window_count'],
                               sparse_rows=r['sparse_rows'],diagnostic_sha256=r['receipt_sha256'])
                except Exception as exc:
                    row.update(state='CANDIDATE_SCHEMA_UNKNOWN',error_type=type(exc).__name__)
                    # Preserve original metadata inventory, never raw values.
                    try:
                        import h5py
                        with h5py.File(path,'r') as h:
                            row['datasets']={k:dict(shape=list(h[k].shape),dtype=str(h[k].dtype))
                                for k in sorted(h)[:128] if isinstance(h.get(k,getlink=True),h5py.HardLink)
                                and isinstance(h[k],h5py.Dataset)}
                            row['attribute_names']=sorted(h.attrs)[:128]
                    except Exception:
                        pass
                rows.append(row)
    return dict(zip_sha256=v3.digest(raw),zip_bytes=len(raw),crc_verified=True,
                members=rows,decoded_members=sum(r['state']=='CANDIDATE_SCHEMA_PASS' for r in rows),
                native_schema_certified=False)


class PairDrive(v3.Drive):
    def __init__(self,session,root,folder_name):
        super().__init__(session)
        self.root=v3.safe_id(root);self.folder_name=folder_name;self.folder=None

    def make_folder(self,parent,folder_name):
        v3.require(parent==self.root and folder_name==self.folder_name and self.folder is None,
                   'isolated namespace required')
        v3.require(self.find(parent,folder_name) is None,'existing trial preserved')
        item=super().make_folder(parent,folder_name)
        self.folder=v3.check_item(item,parent,folder_name,True)
        return item

    def upload(self,parent,filename,data,mime):
        permitted=(filename in ('AF.zip','AFA.zip') and mime=='application/zip' and len(data)<=CAP)
        permitted=permitted or (filename=='receipt.json' and mime=='application/json' and len(data)<=trial.CAP)
        v3.require(parent==self.folder and self.folder is not None and permitted,'private scope')
        v3.require(self.find(parent,filename) is None,'existing object preserved')
        return super().upload(parent,filename,data,mime)


def make_receipt(payloads,source,window,run_id):
    doc=dict(schema=SCHEMA,run_id=run_id,target_utc=TARGET.isoformat(),
             sensing_start=window[0].isoformat(),sensing_end=window[1].isoformat(),
             products={k:dict(collection=COLLECTIONS[k],product=source[k],**inspect(payloads[k],k))
                       for k in COLLECTIONS},
             provider_checksum_verified=False,local_exposure_verified=False,
             physical_flash_density=None,lightning_jump=None,operational=False,
             ledger_eligible=False,recurring_restore_verified=False)
    doc['receipt_sha256']=v3.digest(trial.canonical(doc))
    return doc


def verify(payloads,doc,run_id):
    body=dict(doc);digest=body.pop('receipt_sha256')
    v3.require(digest==v3.digest(trial.canonical(body)) and doc['schema']==SCHEMA and
               doc['run_id']==run_id and doc['target_utc']==TARGET.isoformat() and
               doc['operational'] is False and doc['ledger_eligible'] is False and
               doc['local_exposure_verified'] is False and
               doc['provider_checksum_verified'] is False and doc['recurring_restore_verified'] is False and
               doc['physical_flash_density'] is None and doc['lightning_jump'] is None,'receipt identity')
    a,b=(datetime.fromisoformat(doc[k]) for k in ('sensing_start','sensing_end'))
    v3.require(a.utcoffset()==timedelta(0) and b.utcoffset()==timedelta(0) and
               a<b<=TARGET and TARGET-b<=timedelta(minutes=10),'pair support')
    v3.require(set(doc['products'])==set(payloads)==set(COLLECTIONS),'product inventory')
    for k in COLLECTIONS:
        expected=dict(doc['products'][k]);source=expected.pop('product')
        v3.require(isinstance(source,str) and bool(source) and expected.pop('collection')==COLLECTIONS[k],
                   'product identity')
        v3.require(inspect(payloads[k],k)==expected,'native diagnostic replay mismatch')


def persist(drive,root,run_id,payloads,doc):
    verify(payloads,doc,run_id)
    receipt=trial.canonical(doc)
    v3.require(len(receipt)<=trial.CAP,'receipt byte cap before creation')
    folder=v3.check_item(drive.make_folder(root,name(run_id)),root,name(run_id),True)
    v3.require(trial.verified_child(drive,root,name(run_id),True)==folder,'folder identity')
    for k in COLLECTIONS:
        filename=k+'.zip';raw=payloads[k]
        item=drive.upload(folder,filename,raw,'application/zip')
        fid=v3.check_item(item,folder,filename)
        v3.require(trial.verified_child(drive,folder,filename)==fid,'object identity')
        v3.verify_remote(drive,fid,raw,CAP)
    trial.publish(drive,folder,'receipt.json',receipt)


def restore(drive,root,run_id):
    folder=trial.verified_child(drive,root,name(run_id),True)
    doc=json.loads(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    payloads={k:drive.read(trial.verified_child(drive,folder,k+'.zip'),CAP) for k in COLLECTIONS}
    verify(payloads,doc,run_id)
    return doc


def report(state,doc):
    return dict(state=state,sensing_start=doc['sensing_start'],sensing_end=doc['sensing_end'],
                products={k:{'bytes':v['zip_bytes'],'crc_verified':v['crc_verified'],
                    'members':len(v['members']),'decoded_members':v['decoded_members']}
                    for k,v in doc['products'].items()},
                provider_checksum_verified=False,local_exposure_verified=False,
                native_schema_certified=False,operational=False,ledger_eligible=False,
                recurring_restore_verified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('write','restore'));p.add_argument('--run-id',required=True)
    p.add_argument('--execute',action='store_true');a=p.parse_args()
    if a.execute!=(a.mode=='write'):
        p.error('write requires execute, restore forbids it')
    try:
        from requests import Session
        root=archive_root(os.environ);store=GDriveStore()
        with Session() as session:
            if a.mode=='write':
                import eumdac
                from importlib.metadata import version
                from li_fci_source import oauth_token
                v3.require(version('eumdac')=='4.0.0','EUMDAC version')
                ds=eumdac.DataStore(oauth_token())
                products,window=select_pair({k:ds.get_collection(v) for k,v in COLLECTIONS.items()},TARGET)
                payloads={k:download(p) for k,p in products.items()}
                doc=make_receipt(payloads,{k:str(p) for k,p in products.items()},window,a.run_id)
                persist(PairDrive(trial.CreateSession(store,session),root,name(a.run_id)),root,a.run_id,payloads,doc)
                result=report('NATIVE_PAIR_PERSISTED',doc)
            else:
                result=report('NATIVE_PAIR_INDEPENDENT_READBACK_PASS',
                              restore(v3.Drive(ArchiveReadSession(store,session)),root,a.run_id))
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False,
                    ledger_eligible=False,local_exposure_verified=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':raise SystemExit(main())
