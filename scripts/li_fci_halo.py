"""FCI native-grid halo: derive and verify privately, no new provider acquisition."""
import argparse
import io
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import li_fci_crop as crop
import li_fci_native as native
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

HALO=17
MAX_CELLS=500000
SCHEMA='li-fci-halo-v1'
KEYS=('lon','lat','ir','wv','roi')


def name(run_id):
    crop.name(run_id)
    return 'li-fci-halo-'+run_id


def extract(scene):
    area=scene['ir_105'].attrs['area']
    v3.require(area==scene['wv_63'].attrs['area'],'channel grids')
    out={}
    for region,box in crop.source.BOXES.items():
        x0,y0,x1,y1=crop.source.bounds(area,box)
        x0,y0,x1,y1=x0-HALO,y0-HALO,x1+HALO,y1+HALO
        if not (0<=x0<=x1<area.width and 0<=y0<=y1<area.height):
            continue  # Geometric absence only; never pad or downgrade an integrity failure.
        v3.require((x1-x0+1)*(y1-y0+1)<=MAX_CELLS,'halo cell cap')
        sl=(slice(y0,y1+1),slice(x0,x1+1))
        lon,lat=area.get_lonlats(data_slice=sl)
        w,s,e,n=box
        roi=(lon>=w)&(lon<=e)&(lat>=s)&(lat<=n)
        for k,a in zip(KEYS,(lon,lat,scene['ir_105'][sl].values,
                             scene['wv_63'][sl].values,roi)):
            out[region+'_'+k]=np.asarray(a,dtype=bool if k=='roi' else np.float64)
    summarize(out)
    return out


def summarize(arrays):
    present={r for r in crop.source.BOXES if r+'_roi' in arrays}
    v3.require(bool(present) and set(arrays)=={r+'_'+k for r in present for k in KEYS},'halo fields')
    result={}
    for region,box in crop.source.BOXES.items():
        if region not in present:
            result[region]=dict(state='UNKNOWN_NATIVE_MARGIN',motion_verified=False)
            continue
        lon,lat,ir,wv,roi=(arrays[region+'_'+k] for k in KEYS)
        v3.require(lon.ndim==2 and 0<lon.size<=MAX_CELLS and
                   all(x.shape==lon.shape for x in (lat,ir,wv,roi)) and
                   all(x.dtype==np.dtype('float64') for x in (lon,lat,ir,wv)) and
                   roi.dtype==np.dtype('bool') and np.isfinite(lon).all() and
                   np.isfinite(lat).all() and roi.any(),'halo layout')
        w,s,e,n=box
        v3.require(np.array_equal(roi,(lon>=w)&(lon<=e)&(lat>=s)&(lat<=n)),'ROI identity')
        y,x=np.nonzero(roi)
        v3.require(min(x.min(),y.min(),roi.shape[1]-1-x.max(),roi.shape[0]-1-y.max())>=HALO,
                   'insufficient actual ROI margin')
        valid=np.isfinite(ir)&np.isfinite(wv)&(ir>0)&(wv>0)
        v3.require(valid[roi].mean()>=.95,'insufficient ROI coverage')
        result[region]=dict(state='NATIVE_HALO_COMPLETE',rows=lon.shape[0],cols=lon.shape[1],roi_pixels=int(roi.sum()),
                            halo_pixels=int((~roi).sum()),valid_fraction=float(valid.mean()))
    return result


def decode(raw):
    v3.require(0<len(raw)<=crop.MAX_CROP,'halo byte cap')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        names={i.filename for i in infos}
        present={r for r in crop.source.BOXES if r+'_roi.npy' in names}
        expected={r+'_'+k+'.npy' for r in present for k in KEYS}
        v3.require(bool(present) and len(infos)==len(expected) and names==expected and
                   all(i.file_size<=MAX_CELLS*8+1024 for i in infos) and
                   z.testzip() is None,'halo ZIP layout')
    with np.load(io.BytesIO(raw),allow_pickle=False) as data:
        arrays={k:data[k] for k in data.files}
    summarize(arrays)
    return arrays


def original(drive,root,source_run,archive,reader=crop.source.read):
    folder=trial.verified_child(drive,root,native.namespace(source_run),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),crop.MAX_CROP)
    doc=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    rows=native.validate(doc,raw,source_run,archive)
    with tempfile.TemporaryDirectory(prefix='private-halo-') as tmp:
        paths=[]
        for row in rows:
            data=drive.read(trial.verified_child(drive,folder,row['object']),native.MAX_CHUNK)
            native.check(data,row)
            path=Path(tmp)/row['basename']
            with path.open('xb') as f:
                f.write(data)
            paths.append(str(path))
        scene=reader(paths)
        native.exact_arrays(raw,crop.arrays_from_scene(scene))
        arrays=extract(scene)
        with np.load(io.BytesIO(raw),allow_pickle=False) as saved:
            for region in crop.source.BOXES:
                if region+'_roi' not in arrays:
                    continue
                mask=arrays[region+'_roi']
                for k in crop.FIELDS:
                    v3.require(np.array_equal(arrays[region+'_'+k][mask],saved[region+'_'+k],equal_nan=True),
                               'ROI differs from original crop')
    return doc,arrays


def envelope(run_id,source_run,doc,raw,arrays,archive):
    receipt=dict(schema=SCHEMA,run_id=run_id,source_run=source_run,
                 source_receipt_sha256=doc['receipt_sha256'],source_sensing_end=doc['crop']['source']['sensing_end'],
                 halo_pixels=HALO,crop_sha256=v3.digest(raw),crop_bytes=len(raw),regions=summarize(arrays),
                 motion_verified=False,operational=False,scheduled_execution_verified=False)
    receipt['receipt_sha256']=archive.sha(archive.canonical(receipt))
    return receipt


def verify(receipt,raw,run_id,source_run,doc,arrays,archive):
    restored=decode(raw)
    v3.require(receipt==envelope(run_id,source_run,doc,raw,arrays,archive),'halo evidence mismatch')
    v3.require(all(np.array_equal(restored[k],arrays[k],equal_nan=True) for k in arrays),'halo replay differs')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('write','restore'))
    p.add_argument('--run-id',required=True)
    p.add_argument('--source-run',required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if a.execute!=(a.mode=='write'):
        p.error('write requires execute; restore forbids it')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        root=archive_root(os.environ)
        store=GDriveStore()
        with Session() as session:
            read=v3.Drive(ArchiveReadSession(store,session))
            doc,arrays=original(read,root,a.source_run,archive)
            if a.mode=='write':
                raw=crop.encode(arrays)
                receipt=envelope(a.run_id,a.source_run,doc,raw,arrays,archive)
                verify(receipt,raw,a.run_id,a.source_run,doc,arrays,archive)
                drive=crop.CropDrive(trial.CreateSession(store,session),root,name(a.run_id))
                folder=v3.check_item(drive.make_folder(root,name(a.run_id)),root,name(a.run_id),True)
                v3.require(trial.verified_child(drive,root,name(a.run_id),True)==folder,'halo namespace')
                native.put(drive,folder,'crop.npz',raw,crop.MAX_CROP)
                trial.publish(drive,folder,'receipt.json',archive.canonical(receipt))
                state='FCI_NATIVE_HALO_PERSISTED'
            else:
                folder=trial.verified_child(read,root,name(a.run_id),True)
                raw=read.read(trial.verified_child(read,folder,'crop.npz'),crop.MAX_CROP)
                receipt=archive.strict_json(read.read(trial.verified_child(read,folder,'receipt.json'),trial.CAP))
                verify(receipt,raw,a.run_id,a.source_run,doc,arrays,archive)
                state='FCI_NATIVE_HALO_INDEPENDENT_REPLAY_PASS'
        complete=sum(r['state']=='NATIVE_HALO_COMPLETE' for r in receipt['regions'].values())
        if complete!=len(crop.source.BOXES):
            state='FCI_NATIVE_HALO_PARTIAL_PERSISTED' if a.mode=='write' else 'FCI_NATIVE_HALO_PARTIAL_INDEPENDENT_REPLAY_PASS'
        result=dict(state=state,complete_regions=complete,regions=receipt['regions'],crop_bytes=len(raw),
                    motion_verified=False,operational=False)
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,motion_verified=False,operational=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
