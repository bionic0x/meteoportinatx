"""Research association of LI raw centres with apparent FCI cold centres.

All results are sensitivity diagnostics, not local exposure or lightning-jump
certification. No new provider requests. Fixed footprint for temporal comparison.
"""
import argparse
from datetime import datetime, timedelta, timezone
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile

import numpy as np
from pyproj import Geod
import li_fci_crop as fci
import li_v3_joint as joint
import li_v3_event_time as event
import li_drive_reconcile_v3 as v3
import li_v3_persistence_trial as trial
from li_v3_restore_evidence import EvidenceDrive
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

HEIGHTS=(8,12,16)
RADII=(10,20,50)
STEP=120
BINS=15
SCHEMA='li-fci-fixed-centre-research-v1'
SOURCE='50826515492'
GEOD=Geod(ellps='WGS84')


def correct(lon,lat,h):
    """Spherical SAT-03 ray geometry, nominal sub-satellite lon 0."""
    v3.require(-180<=lon<=180 and -90<=lat<=90 and h in HEIGHTS,'sensitivity scenario')
    phi,lam=map(math.radians,(lat,lon))
    ground=6371*np.array([math.cos(phi)*math.cos(lam),math.cos(phi)*math.sin(lam),math.sin(phi)])
    ray=np.array([42164.,0.,0.])-ground
    v3.require(ground@ray>0,'not visible')
    unit=ray/np.linalg.norm(ray)
    along=ground@unit
    point=ground+unit*(math.sqrt(along**2+h*(12742+h))-along)
    return (math.degrees(math.atan2(point[1],point[0])),
            math.degrees(math.atan2(point[2],math.hypot(*point[:2]))))


def acceleration(counts,states):
    # Descriptive standardized increment, not a calibrated lightning jump.
    if len(counts)<8 or any(s!='NATIVE_SUPPORT_FULL' for s in states[-8:]) or any(x is None for x in counts[-8:]):
        return None
    diff=np.diff(np.asarray(counts[-8:],dtype=float))/2
    baseline=diff[:-1]
    sigma=float(baseline.std(ddof=1))
    if not sigma>0:
        return None
    return dict(last_change_records_per_min=float(diff[-1]),
                prior_mean_change=float(baseline.mean()),prior_sample_sd=sigma,
                standardized_change=float((diff[-1]-baseline.mean())/sigma),
                baseline_changes=len(baseline),physical_lightning_jump=None)


def diagnose(products,end,centres):
    v3.require(end.utcoffset()==timedelta(0) and bool(centres) and len(centres)<=16,'diagnostic bounds')
    stop=event.seconds(end)
    start=stop-STEP*BINS
    locations={(key,h):correct(*xy,h) for key,xy in centres.items() for h in HEIGHTS}
    counts={k:{r:np.zeros(BINS,dtype=np.int64) for r in RADII} for k in locations}
    seen={}
    support=[]
    clear=[]
    total=0
    before_own=0
    after_own=0
    for p,data in products:
        name,sha=p['product'],p['sha256']
        v3.require(event.archive.HEX.fullmatch(sha),'native digest')
        if name in seen:
            v3.require(seen[name]==sha,'conflicting native identity')
            continue
        seen[name]=sha
        a,b=event.seconds(event.utc(p['start'])),event.seconds(event.utc(p['end']))
        v3.require(b-a==600,'native cycle duration')
        t=np.asarray(data['flash_time'])
        lon,lat,ids=(np.asarray(data[k]) for k in ('longitude','latitude','flash_id'))
        v3.require(t.ndim==1 and t.shape==lon.shape==lat.shape==ids.shape and ids.dtype.kind=='u' and
                   len(np.unique(ids))==len(ids) and
                   all(np.isfinite(x).all() for x in (t,lon,lat)) and
                   (abs(lat)<=90).all() and (abs(lon)<=180).all(),'native rows')
        total+=len(t)
        v3.require(total<=event.MAX_ROWS,'native row cap')
        support.append((a,b))
        if p['quality_clear'] is True:
            clear.append((a,b))
        take=(t>=start)&(t<stop)
        before_own+=int((take&(t<a)).sum())
        after_own+=int((take&(t>=b)).sum())
        if not take.any():
            continue
        index=np.floor((t[take]-start)/STEP).astype(np.int64)
        for key,(x,y) in locations.items():
            _,_,dist=GEOD.inv(np.full(index.size,x),np.full(index.size,y),lon[take],lat[take])
            for radius in RADII:
                counts[key][radius]+=np.bincount(index[dist<=radius*1000],minlength=BINS)
    states=[]
    windows=[]
    for i in range(BINS):
        a,b=start+i*STEP,start+(i+1)*STEP
        covered=event.union_seconds(support,a,b)
        good=event.union_seconds(clear,a,b)
        state=('NATIVE_SUPPORT_FULL' if covered==good==STEP else
               'NATIVE_SUPPORT_QUALITY_FLAGGED' if covered==STEP else
               'NATIVE_SUPPORT_PARTIAL' if covered else 'NATIVE_SUPPORT_UNKNOWN')
        states.append(state)
        windows.append(dict(start=(end-timedelta(seconds=STEP*(BINS-i))).isoformat(),
                            end=(end-timedelta(seconds=STEP*(BINS-i-1))).isoformat(),
                            state=state,native_support_seconds=covered,clear_quality_seconds=good))
    regions={}
    for (key,h),loc in locations.items():
        radii={}
        for r,series in counts[key,h].items():
            values=[int(v) if v or windows[i]['native_support_seconds'] else None for i,v in enumerate(series)]
            radii[str(r)]=dict(raw_received_centres=values,record_acceleration=acceleration(values,states))
        regions.setdefault(key,{})[str(h)]=dict(corrected_centre=list(loc),radius_km=radii)
    return dict(schema=SCHEMA,scope='FIXED_CENTRE_PARALLAX_SENSITIVITY',
                sensing_end_utc=end.isoformat(),windows=windows,regions=regions,
                unique_native_products=len(seen),decoded_records=total,
                records_before_own_cycle=before_own,records_after_own_cycle=after_own,
                local_exposure_verified=False,delivery_tail_complete_verified=False,
                physical_flash_deduplication_verified=False,physical_flash_density=None,
                lightning_jump=None,operational=False)


def compute(drive,root,archive,metadata,token):
    meta=joint.run_info(SOURCE,metadata,token)
    hour,_=joint.hour_for(meta)
    v3.require(meta['status']=='completed' and meta['conclusion']=='success','source workflow')
    doc=joint.read(drive,root,meta,hour,archive)
    marker=doc['li']['marker']
    ns=trial.verified_child(drive,root,trial.trial_name(SOURCE),True)
    folder=trial.verified_child(drive,root,fci.name(SOURCE),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),fci.MAX_CROP)
    fci.verify(raw,doc['fci'],SOURCE,archive)
    centres={}
    with np.load(io.BytesIO(raw),allow_pickle=False) as arrays:
        for region in fci.source.BOXES:
            ir=arrays[region+'_ir']
            valid=np.isfinite(ir)&(ir>0)&(ir<=245)
            if valid.any():
                i=int(np.nanargmin(np.where(valid,ir,np.nan)))
                centres[region]=(float(arrays[region+'_lon'][i]),float(arrays[region+'_lat'][i]))
    end=joint.utc(doc['fci']['source']['sensing_end'])
    with tempfile.TemporaryDirectory(prefix='private-li-fci-association-') as tmp:
        stage=trial.stage_capture(drive,ns,marker['source'],Path(tmp),archive)
        result=diagnose(event.native_products([(stage/'snapshot.zip',marker['snapshot_sha256'])]),end,centres)
    result['source_joint_receipt_sha256']=doc['receipt_sha256']
    result['source_run']=SOURCE
    result['receipt_sha256']=archive.sha(archive.canonical(result))
    return result


def name(run_id):
    fci.name(run_id)
    return 'li-fci-association-'+run_id


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('publish','read'))
    p.add_argument('--run-id',required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if a.execute!=(a.mode=='publish'):
        p.error('publish requires execute; read forbids it')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        root=archive_root(os.environ)
        store=GDriveStore()
        with Session() as session,Session() as metadata:
            read=v3.Drive(ArchiveReadSession(store,session))
            result=compute(read,root,archive,metadata,os.getenv('GITHUB_TOKEN'))
            if a.mode=='publish':
                drive=EvidenceDrive(trial.CreateSession(store,session),root,name(a.run_id))
                folder=v3.check_item(drive.make_folder(root,name(a.run_id)),root,name(a.run_id),True)
                v3.require(trial.verified_child(drive,root,name(a.run_id),True)==folder,'association namespace')
                trial.publish(drive,folder,'evidence.json',archive.canonical(result))
                state='LI_FCI_ASSOCIATION_DIAGNOSTIC_PERSISTED'
            else:
                folder=trial.verified_child(read,root,name(a.run_id),True)
                raw=read.read(trial.verified_child(read,folder,'evidence.json'),trial.CAP)
                v3.require(archive.strict_json(raw)==result,'association independent replay differs')
                state='LI_FCI_ASSOCIATION_INDEPENDENT_REPLAY_PASS'
        summary=dict(state=state,unique_native_products=result['unique_native_products'],
                     full_clear_native_bins=sum(w['state']=='NATIVE_SUPPORT_FULL' for w in result['windows']),
                     total_bins=len(result['windows']),domains=len(result['regions']),
                     nonzero_record_series=sum(any(v is not None and v>0 for v in r['raw_received_centres'])
                         for heights in result['regions'].values() for h in heights.values() for r in h['radius_km'].values()),
                     physical_flash_density=None,lightning_jump=None,operational=False)
    except Exception as exc:
        summary=dict(state='UNKNOWN',error_type=type(exc).__name__,lightning_jump=None,operational=False)
    print(json.dumps(summary,indent=2,allow_nan=False))
    return 2 if summary['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
