"""Private native sequence capture/replay library, no autonomous credential entrypoint.

Legacy core crop schema remains unchanged. Expanded Pyrenees geometry and
normalized array digests are attached to the existing native receipt metadata.
"""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import tempfile

import numpy as np
import li_fci_buffered_domain as buffered
import li_fci_crop as crop
import li_fci_halo_select as selection
import li_fci_local_reader as local
import li_fci_native as native
import li_fci_sequence_plan as plan
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial


def select_chunks(names,get_area):
    return selection.select(names,get_area,
        bounds=lambda area,_:crop.source.bounds(area,buffered.COVERAGE))


def digest(a):
    a=np.asarray(a)
    if a.dtype==np.bool_:
        b=np.ascontiguousarray(a,dtype='u1')
    else:
        b=np.array(a,dtype='<f8',order='C',copy=True)
        b[np.isnan(b)]=np.nan
    return hashlib.sha256(b.tobytes()).hexdigest()


def buffer_receipt(x,y,crs,ir,wv):
    b=buffered.from_grid(x,y,crs,ir,wv)
    roi=b['tracking_mask']
    i,j=np.nonzero(roi)
    v3.require(min(i.min(),j.min(),roi.shape[0]-1-i.max(),roi.shape[1]-1-j.max())>=selection.HALO,
               'full expanded tracking halo required')
    v3.require(b['tracking_paired_available_fraction']>=.95 and b['core_paired_available_fraction']>=.95,
               'insufficient expanded calibrated support')
    return dict(schema='fci-pyrenees-expanded-halo-v1',shape=list(roi.shape),
                core_pixels=b['core_pixels'],tracking_pixels=b['tracking_pixels'],
                halo_pixels=selection.HALO,
                core_paired_available_fraction=b['core_paired_available_fraction'],
                tracking_paired_available_fraction=b['tracking_paired_available_fraction'],
                digests={k:digest(b[k]) for k in ('x_m','y_m','core_mask','tracking_mask',
                                                  'ir105_bt_k','wv63_bt_k','bt_available')},
                native_quality_verified=False,operational=False)


def expanded(scene):
    area=scene['ir_105'].attrs['area']
    v3.require(area==scene['wv_63'].attrs['area'],'channel grid mismatch')
    x0,y0,x1,y1=crop.source.bounds(area,buffered.TRACK)
    h=selection.HALO
    x0,y0,x1,y1=x0-h,y0-h,x1+h,y1+h
    v3.require(0<=x0<=x1<area.width and 0<=y0<=y1<area.height and
               (x1-x0+1)*(y1-y0+1)<=buffered.MAX_PIXELS,'expanded native bounds unavailable')
    x,y=area.get_proj_vectors()
    s=(slice(y0,y1+1),slice(x0,x1+1))
    return buffer_receipt(x[s[1]],y[s[0]],area.crs,
                          scene['ir_105'][s].values,scene['wv_63'][s].values)


def clear_reader(paths):
    # Existing Satpy reader uses a global memory filesystem. Remove only
    # these private scene keys, not other cached datasets.
    import fsspec
    fs=fsspec.filesystem('memory')
    for path in paths:
        key='/sat02/'+Path(path).name
        if fs.exists(key):
            fs.rm(key)


def write_sequence(collection,session,store,root,run_id,count,archive,requested=None):
    run_ids=plan.ids(run_id,count)
    products=plan.select(collection,count,datetime.now(timezone.utc),requested)
    summaries=[]
    for rid,product in zip(run_ids,products):
        with tempfile.TemporaryDirectory(prefix='private-fci-sequence-') as tmp:
            directory=Path(tmp)
            geometry={}
            def validate(scene):
                geometry.update(expanded(scene))
                return selection.validate_scene(scene)
            def reader(paths):
                clear_reader(paths)
                return local.read(paths)
            try:
                raw,meta=crop.acquire(product,directory,select_chunks,validate,
                                     area_probe=local.strip,scene_reader=reader)
                meta['sensing_end']=plan.end(product).isoformat()
                meta['buffered_geometry']=geometry
                drive=native.NativeDrive(trial.CreateSession(store,session),root,native.namespace(rid))
                summaries.append(native.persist(drive,root,rid,raw,meta,directory,archive))
            finally:
                clear_reader(directory.iterdir())
    return dict(state='FCI_SEQUENCE_NATIVE_PERSISTED',source_runs=run_ids,
                scenes=len(summaries),native_bytes=sum(s['native_bytes'] for s in summaries),
                native_replay_verified=False,operational=False,ledger_eligible=False)


def restore_one(drive,root,rid,archive):
    folder=trial.verified_child(drive,root,native.namespace(rid),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),crop.MAX_CROP)
    doc=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    rows=native.validate(doc,raw,rid,archive)
    meta=doc['crop']['source']
    with tempfile.TemporaryDirectory(prefix='private-fci-sequence-restore-') as tmp:
        paths=[]
        for row in rows:
            data=drive.read(trial.verified_child(drive,folder,row['object']),native.MAX_CHUNK)
            native.check(data,row)
            path=Path(tmp)/row['basename']
            with path.open('xb') as f:
                f.write(data)
            paths.append(str(path))
        try:
            clear_reader(paths)
            scene=local.read(paths)
            native.exact_arrays(raw,crop.arrays_from_scene(scene))
            v3.require(selection.validate_scene(scene)==meta['native_halo_geometry']
                       and expanded(scene)==meta['buffered_geometry'],'native expanded replay differs')
        finally:
            clear_reader(paths)
    return dict(product=meta['product'],time=meta['sensing_end'],
                receipt_sha256=doc['receipt_sha256'],buffered_geometry=meta['buffered_geometry'])


def replay_sequence(drive,root,run_id,count,archive):
    sources=[restore_one(drive,root,rid,archive) for rid in plan.ids(run_id,count)]
    intervals=plan.windows([s['product'] for s in sources],datetime.now(timezone.utc))
    v3.require(all(datetime.fromisoformat(s['time'])==b for s,(_,b) in zip(sources,intervals)),
               'source receipt timing differs')
    grid=[(s['buffered_geometry']['shape'],s['buffered_geometry']['digests']['x_m'],
           s['buffered_geometry']['digests']['y_m']) for s in sources]
    v3.require(all(g==grid[0] for g in grid),'expanded sequence grid changed')
    return dict(state='FCI_SEQUENCE_NATIVE_REPLAY_PASS',sources=sources,
                native_replay_verified=True,physical_cell_identity_verified=False,
                operational=False,ledger_eligible=False)
