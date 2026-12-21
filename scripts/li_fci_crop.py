"""FCI selective calibrated regional crop, private append-only replay pilot."""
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

import numpy as np
import li_fci_source as source
import li_drive_reconcile_v3 as v3
import li_gap_recovery as gap
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-fci-crop-v1'
MAX_CROP=16*1024**2
MAX_NATIVE=512*1024**2
MAX_PIXELS=500000
FIELDS=('lon','lat','ir','wv')


def name(run_id):
    v3.require(isinstance(run_id,str) and re.fullmatch(r'[0-9]{1,20}',run_id),'run identity')
    return 'li-fci-validation-'+run_id


class CropDrive(v3.Drive):
    def __init__(self,session,root,folder_name):
        super().__init__(session)
        self.root,self.folder_name=v3.safe_id(root),folder_name
        self.folder=None

    def make_folder(self,parent,folder_name):
        v3.require(parent==self.root and folder_name==self.folder_name and self.folder is None,
                   'one private FCI namespace')
        v3.require(self.find(parent,folder_name) is None,'existing folder preserved')
        item=super().make_folder(parent,folder_name)
        self.folder=v3.check_item(item,parent,folder_name,True)
        return item

    def upload(self,parent,filename,data,mime):
        v3.require(parent==self.folder and self.folder is not None and
                   ((filename=='crop.npz' and mime=='application/octet-stream' and len(data)<=MAX_CROP) or
                    (filename=='receipt.json' and mime=='application/json' and len(data)<=trial.CAP)),
                   'FCI scope restricted')
        v3.require(self.find(parent,filename) is None,'existing object preserved')
        return super().upload(parent,filename,data,mime)


def summarize(arrays):
    regions={}
    for region,box in source.BOXES.items():
        lon,lat,ir,wv=(arrays[region+'_'+k] for k in FIELDS)
        v3.require(lon.ndim==1 and 0<lon.size<=MAX_PIXELS and
                   all(x.shape==lon.shape and x.dtype.kind=='f' for x in (lon,lat,ir,wv)),
                   'crop layout')
        west,south,east,north=box
        v3.require(np.isfinite(lon).all() and np.isfinite(lat).all() and
                   ((lon>=west)&(lon<=east)&(lat>=south)&(lat<=north)).all(),
                   'geographic crop identity')
        regions[region]=dict(source.stats(ir,wv),pixels=int(lon.size))
    return regions


def encode(arrays):
    buf=io.BytesIO()
    np.savez_compressed(buf,**arrays)
    raw=buf.getvalue()
    v3.require(0<len(raw)<=MAX_CROP,'crop byte cap')
    return raw


def decode(raw):
    v3.require(0<len(raw)<=MAX_CROP,'crop byte cap')
    names={r+'_'+k+'.npy' for r in source.BOXES for k in FIELDS}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        v3.require(len(infos)==len(names) and {i.filename for i in infos}==names and
                   sum(i.file_size for i in infos)<=len(names)*(MAX_PIXELS*8+1024) and
                   all(i.file_size<=MAX_PIXELS*8+1024 for i in infos) and z.testzip() is None,
                   'crop ZIP layout')
    with np.load(io.BytesIO(raw),allow_pickle=False) as data:
        arrays={k: data[k] for k in data.files}
    return summarize(arrays)


def arrays_from_scene(scene):
    area=scene['ir_105'].attrs['area']
    arrays={}
    for region,box in source.BOXES.items():
        x0,y0,x1,y1=source.bounds(area,box)
        v3.require(0<=x0<=x1<area.width and 0<=y0<=y1<area.height and
                   (x1-x0+1)*(y1-y0+1)<=MAX_PIXELS,'geographic coverage')
        region_slice=(slice(y0,y1+1),slice(x0,x1+1))
        lon,lat=area.get_lonlats(data_slice=region_slice)
        west,south,east,north=box
        mask=(lon>=west)&(lon<=east)&(lat>=south)&(lat<=north)
        for key,data in zip(FIELDS,(lon,lat,scene['ir_105'][region_slice].values,
                                   scene['wv_63'][region_slice].values)):
            arrays[region+'_'+key]=np.asarray(data[mask],dtype=np.float64)
    return arrays


def acquire(product,directory,selector=source.select,validate_scene=None,
            area_probe=None,scene_reader=source.read):
    paths={}
    hashes={}
    total=0
    def probe(entry):
        nonlocal total
        target=directory/Path(entry).name
        digest=hashlib.sha256()
        count=0
        with product.open(entry=entry) as src,target.open('xb') as dst:
            while block:=src.read(1024**2):
                count+=len(block)
                total+=len(block)
                v3.require(count<=256*1024**2 and total<=MAX_NATIVE,'selective download cap')
                digest.update(block)
                dst.write(block)
        v3.require(count>0,'empty source entry')
        paths[entry]=str(target)
        hashes[entry]=dict(sha256=digest.hexdigest(),bytes=count)
        return area_probe(target) if area_probe is not None else scene_reader([str(target)])['ir_105'].attrs['area']
    selected=selector(source.entries(product.entries),probe)
    scene=scene_reader([paths[k] for k in selected])
    arrays=arrays_from_scene(scene)
    stats=summarize(arrays)
    v3.require(all(r['valid_fraction']>=.95 for r in stats.values()),'insufficient valid pixels')
    meta=dict(product=str(product),sensing_end=product.sensing_end.isoformat(),
              downloaded=hashes,selected=selected,regions=stats)
    if validate_scene is not None:
        meta['native_halo_geometry']=validate_scene(scene)
    return encode(arrays),meta


def scene_end(product):
    end=product.sensing_end
    return end.replace(tzinfo=timezone.utc) if end.tzinfo is None else end.astimezone(timezone.utc)


def select_product(collection,now,target=None):
    if target is None:
        lower,upper=now-timedelta(hours=1),now
    else:
        v3.require(target<=now,'future target')
        lower,upper=target-timedelta(minutes=40),target
    products=list(collection.search(dtstart=lower,dtend=upper))
    v3.require(0<len(products)<=12,'FCI catalogue bound')
    eligible=[p for p in products if lower<=scene_end(p)<=upper]
    v3.require(bool(eligible),'no eligible FCI scene')
    selected=max(eligible,key=scene_end)
    if target is not None:
        v3.require(0<=(target-scene_end(selected)).total_seconds()<=600,'FCI alignment unavailable')
    return selected


def make_receipt(raw,meta,run_id,archive):
    document=dict(schema=SCHEMA,run_id=run_id,source=meta,crop_sha256=v3.digest(raw),
                  crop_bytes=len(raw),native_chunks_preserved=False,
                  scientific_scope='CALIBRATED_CROP_REPLAY',operational=False,
                  scheduled_execution_verified=False)
    document['receipt_sha256']=archive.sha(archive.canonical(document))
    return document


def verify(raw,document,run_id,archive):
    body=dict(document)
    supplied=body.pop('receipt_sha256')
    v3.require(supplied==archive.sha(archive.canonical(body)) and
               document['schema']==SCHEMA and document['run_id']==run_id and
               document['crop_sha256']==v3.digest(raw) and document['crop_bytes']==len(raw) and
               document['native_chunks_preserved'] is False and document['operational'] is False and
               document['scheduled_execution_verified'] is False,'FCI receipt identity')
    meta=document['source']
    v3.require(0<len(meta['selected'])<=len(meta['downloaded'])<=8 and
               len(set(meta['selected']))==len(meta['selected']) and
               set(meta['selected'])<=set(meta['downloaded']) and
               all(re.fullmatch(r'[a-f0-9]{64}',x['sha256']) and
                   0<x['bytes']<=256*1024**2 for x in meta['downloaded'].values()) and
               sum(x['bytes'] for x in meta['downloaded'].values())<=MAX_NATIVE,'source manifest')
    stats=decode(raw)
    v3.require(stats==meta['regions'] and all(x['valid_fraction']>=.95 for x in stats.values()),
               'calibrated crop replay differs')
    return stats


def report(state,document):
    return dict(state=state,selected_chunks=len(document['source']['selected']),
                downloaded_chunks=len(document['source']['downloaded']),
                regions=document['source']['regions'],crop_bytes=document['crop_bytes'],
                native_chunks_preserved=False,operational=False,scheduled_execution_verified=False)


def persist(drive,root,run_id,raw,document,archive):
    verify(raw,document,run_id,archive)
    folder=v3.check_item(drive.make_folder(root,name(run_id)),root,name(run_id),True)
    v3.require(trial.verified_child(drive,root,name(run_id),True)==folder,'FCI namespace mismatch')
    item=drive.upload(folder,'crop.npz',raw,'application/octet-stream')
    fid=v3.check_item(item,folder,'crop.npz')
    v3.require(trial.verified_child(drive,folder,'crop.npz')==fid,'crop identity')
    v3.verify_remote(drive,fid,raw,MAX_CROP)
    trial.publish(drive,folder,'receipt.json',archive.canonical(document))
    return report('FCI_CROP_PERSISTED',document)


def restore(drive,root,run_id,archive):
    folder=trial.verified_child(drive,root,name(run_id),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),MAX_CROP)
    receipt=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    verify(raw,receipt,run_id,archive)
    return report('FCI_INDEPENDENT_CROP_REPLAY_PASS',receipt)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('write','restore'))
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--target-utc',type=gap.utc_hour,help='explicit LI query end; select preceding FCI within 600 s')
    a=parser.parse_args()
    if a.execute!=(a.mode=='write') or (a.target_utc is not None and a.mode!='write'):
        parser.error('write requires execute; restore forbids execute and target')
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
                collection=eumdac.DataStore(source.oauth_token()).get_collection('EO:EUM:DAT:0662')
                now=datetime.now(timezone.utc)
                product=select_product(collection,now,a.target_utc)
                with tempfile.TemporaryDirectory(prefix='private-fci-') as tmp:
                    raw,meta=acquire(product,Path(tmp))
                    meta['sensing_end']=scene_end(product).isoformat()
                    if a.target_utc is not None:
                        meta['target_utc']=a.target_utc.isoformat()
                    doc=make_receipt(raw,meta,a.run_id,archive)
                    result=persist(CropDrive(trial.CreateSession(store,session),root,name(a.run_id)),
                                   root,a.run_id,raw,doc,archive)
            else:
                result=restore(v3.Drive(ArchiveReadSession(store,session)),root,a.run_id,archive)
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False,
                    scheduled_execution_verified=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
