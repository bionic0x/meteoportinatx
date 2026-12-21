"""Two-scene native FCI research pilot, bounded and private."""
import argparse
from datetime import datetime, timedelta, timezone
from itertools import islice
import json
import os
import re
from pathlib import Path
import sys
import tempfile

import li_fci_crop as crop
import li_fci_exact_selection as exact
import li_fci_native as native
import li_fci_halo as halo
import li_fci_halo_select as selection
import li_fci_local_reader as local_reader
import li_fci_multicentre as motion
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
from li_v3_restore_evidence import EvidenceDrive
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-fci-pair-research-v1'


def ids(run_id):
    crop.name(run_id)
    v3.require(len(run_id)<=18,'pair identity length')
    return [run_id+'01',run_id+'02']


def name(run_id):
    ids(run_id)
    return 'li-fci-pair-evidence-'+run_id


def pair_products(collection,now):
    lower=now-timedelta(hours=1)
    products=list(islice(collection.search(dtstart=lower,dtend=now),13))
    v3.require(2<=len(products)<=12,'bounded FCI catalogue')
    by_time={}
    for p in products:
        stamp=crop.scene_end(p)
        if lower<=stamp<=now:
            v3.require(stamp not in by_time,'ambiguous sensing time')
            by_time[stamp]=p
    times=sorted(by_time)
    v3.require(len(times)>=2,'missing FCI pair')
    a,b=times[-2:]
    v3.require(598<=(b-a).total_seconds()<=602 and str(by_time[a])!=str(by_time[b]),
               'latest scenes not consecutive')
    return [by_time[a],by_time[b]]


def write_pair(collection,session,store,root,run_id,archive,requested=None):
    run_ids=ids(run_id)
    now=datetime.now(timezone.utc)
    products=pair_products(collection,now) if requested is None else exact.select(collection,requested,now)
    summaries=[]
    for rid,product in zip(run_ids,products):
        with tempfile.TemporaryDirectory(prefix='private-fci-pair-') as tmp:
            raw,meta=crop.acquire(product,Path(tmp),selection.select,selection.validate_scene,
                                  area_probe=local_reader.strip,scene_reader=local_reader.read)
            meta['sensing_end']=crop.scene_end(product).isoformat()
            drive=native.NativeDrive(trial.CreateSession(store,session),root,native.namespace(rid))
            summaries.append(native.persist(drive,root,rid,raw,meta,Path(tmp),archive))
    return dict(state='FCI_PAIR_NATIVE_PERSISTED',scenes=len(summaries),
                native_bytes=sum(r['native_bytes'] for r in summaries),
                operational=False,scheduled_execution_verified=False)


def stamp(doc):
    value=datetime.fromisoformat(doc['crop']['source']['sensing_end'].replace('Z','+00:00'))
    v3.require(value.tzinfo is not None and value.utcoffset()==timedelta(0),'UTC sensing identity')
    return value


def envelope(run_id,docs,arrays,archive):
    times=[stamp(d) for d in docs]
    seconds=(times[1]-times[0]).total_seconds()
    v3.require(598<=seconds<=602 and
               docs[0]['crop']['source']['product']!=docs[1]['crop']['source']['product'],
               'source pair not consecutive')
    for doc,a,rid in zip(docs,arrays,ids(run_id)):
        actual=halo.summarize(a)
        expected=dict(halo_pixels=selection.HALO,regions=actual,geometry='NATIVE_GRID_NO_RESAMPLING')
        v3.require(doc['crop']['run_id']==rid and doc['crop']['source']['native_halo_geometry']==expected and
                   all(x['state']=='NATIVE_HALO_COMPLETE' for x in actual.values()),'native halo identity')
    results=motion.regions(*arrays,seconds)
    receipt=dict(schema=SCHEMA,run_id=run_id,source_runs=ids(run_id),
                 source_receipts=[d['receipt_sha256'] for d in docs],
                 sensing_end_utc=[t.isoformat() for t in times],seconds=seconds,regions=results,
                 native_replay_verified=True,motion_ground_truth_verified=False,
                 operational=False,scheduled_execution_verified=False)
    receipt['receipt_sha256']=archive.sha(archive.canonical(receipt))
    return receipt


def replay(drive,root,run_id,archive):
    pairs=[halo.original(drive,root,rid,archive,reader=local_reader.read) for rid in ids(run_id)]
    docs,arrays=zip(*pairs)
    return envelope(run_id,docs,arrays,archive)


def summary(state,doc):
    return dict(state=state,seconds=doc['seconds'],regions={
        k:dict(state=r['state'],candidate_centres=r['candidate_centres'],
               accepted=r['accepted'],rejected=r['rejected']) for k,r in doc['regions'].items()},
        native_replay_verified=True,motion_ground_truth_verified=False,operational=False,
        scheduled_execution_verified=False)


def publish(session,store,root,run_id,archive):
    doc=replay(v3.Drive(ArchiveReadSession(store,session)),root,run_id,archive)
    drive=EvidenceDrive(trial.CreateSession(store,session),root,name(run_id))
    folder=v3.check_item(drive.make_folder(root,name(run_id)),root,name(run_id),True)
    v3.require(trial.verified_child(drive,root,name(run_id),True)==folder,'pair namespace')
    trial.publish(drive,folder,'evidence.json',archive.canonical(doc))
    return summary('FCI_PAIR_INDEPENDENT_NATIVE_REPLAY_PASS',doc)


def read(drive,root,run_id,archive):
    folder=trial.verified_child(drive,root,name(run_id),True)
    raw=drive.read(trial.verified_child(drive,folder,'evidence.json'),trial.CAP)
    doc=archive.strict_json(raw)
    expected=replay(drive,root,run_id,archive)
    v3.require(doc==expected,'pair evidence replay differs')
    return summary('FCI_PAIR_EVIDENCE_INDEPENDENT_REPLAY_PASS',doc)


def preflight():
    """Import exactly the reviewed runtime stack before any credentials or I/O."""
    from importlib.metadata import version
    import importlib
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
    for module in ('geo_obs_li_archive','requests','eumdac','eumdac.token','numpy',
                   'h5py','h5netcdf','hdf5plugin','fsspec','xarray','dask.array',
                   'satpy','satpy.readers.core.remote','pyproj','pyresample'):
        importlib.import_module(module)
    for module,attributes in (('eumdac.token',('Creds','OAuth2Token')),
                              ('satpy',('Scene',)),('satpy.readers.core.remote',('FSFile',))):
        for attr in attributes:
            v3.require(hasattr(importlib.import_module(module),attr),'runtime interface mismatch')
    import h5py
    import hdf5plugin
    v3.require(version('eumdac')=='4.0.0' and version('satpy')=='0.60.0','provider/decoder version')
    v3.require(h5py.h5z.filter_avail(hdf5plugin.FciDecomp.filter_id),'FCIDECOMP filter unavailable')
    return dict(state='FCI_PAIR_PREFLIGHT_PASS',operational=False)


def module_label(exc):
    name=getattr(exc,'name',None)
    return name if isinstance(name,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,100}',name) else 'UNKNOWN'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('preflight','write','publish','read'))
    p.add_argument('--run-id')
    p.add_argument('--execute',action='store_true')
    p.add_argument('--historical-product',action='append',help='exact FDHSI product ID; provide twice in sensing order')
    a=p.parse_args()
    if a.execute!=(a.mode in ('write','publish')) or (a.mode!='preflight' and not a.run_id) or (a.mode=='preflight' and a.run_id is not None):
        p.error('write and publish require execute; read forbids it')
    if a.historical_product is not None and a.mode!='write':
        p.error('historical product selection is write-only')
    stage='PREFLIGHT'
    try:
        if a.historical_product is not None:
            exact.validate(a.historical_product,datetime.now(timezone.utc))
        if a.mode=='preflight':
            print(json.dumps(preflight(),indent=2))
            return 0
        preflight()
        stage='ARCHIVE_SETUP'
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
                stage='PROVIDER_CATALOGUE'
                collection=eumdac.DataStore(crop.source.oauth_token()).get_collection('EO:EUM:DAT:0662')
                stage='PAIR_SELECTION_ACQUISITION_PERSISTENCE'
                result=write_pair(collection,session,store,root,a.run_id,archive,a.historical_product)
            elif a.mode=='publish':
                stage='PRIVATE_SCIENTIFIC_REPLAY'
                result=publish(session,store,root,a.run_id,archive)
            else:
                stage='PRIVATE_READBACK'
                result=read(v3.Drive(ArchiveReadSession(store,session)),root,a.run_id,archive)
    except Exception as exc:
        result=dict(state='UNKNOWN',stage=stage,error_type=type(exc).__name__,operational=False,
                    scheduled_execution_verified=False)
        if isinstance(exc,ModuleNotFoundError):
            result['missing_module']=module_label(exc)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
