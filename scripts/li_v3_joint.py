"""Joint private LI/FCI certification and trusted scheduler audit."""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import li_drive_reconcile_v3 as v3
import li_gap_recovery as gap
import li_v3_persistence_trial as trial
import li_v3_restore_evidence as evidence
import li_v3_native_persist as native
import li_fci_crop as fci
import li_v3_recurrence as recurrence
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-fci-joint-evidence-v1'
REPO='bionic0x/meteoportinatx'
WORKFLOW='.github/workflows/geo-obs-joint-hourly-candidate.yml'


def utc(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    v3.require(dt.utcoffset() is not None and dt.utcoffset().total_seconds()==0,'UTC timestamp')
    return dt


def run_info(run_id,session,token):
    v3.require(re.fullmatch(r'[0-9]{1,20}',run_id),'run identity')
    url='https://api.github.com/repos/'+REPO+'/actions/runs/'+run_id
    headers={'Accept':'application/vnd.github+json'}
    if token:
        headers['Authorization']='Bearer '+token
    response=session.get(url,headers=headers,timeout=(10,30),allow_redirects=False)
    v3.require(response.status_code==200,'GitHub run metadata unavailable')
    obj=response.json()
    path=obj['path']
    v3.require(str(obj['id'])==run_id and obj['repository']['full_name']==REPO and
               path.split('@',1)[0]==WORKFLOW and obj['run_attempt']==1 and
               obj['event'] in ('schedule','pull_request') and
               re.fullmatch(r'[0-9a-f]{40}',obj['head_sha']),'scheduler identity mismatch')
    if obj['event']=='schedule':
        v3.require(obj['head_branch']=='main','unexpected scheduled branch')
    return dict(run_id=run_id,event=obj['event'],path=WORKFLOW,head_sha=obj['head_sha'],
                head_branch=obj['head_branch'],created_at=utc(obj['created_at']).isoformat(),
                run_attempt=1,status=obj['status'],conclusion=obj['conclusion'],
                updated_at=utc(obj['updated_at']).isoformat())


def require_scheduled_write(meta):
    """Historical PR receipts remain readable, but new joint evidence is schedule-only."""
    v3.require(meta['event']=='schedule' and meta['head_branch']=='main' and
               meta['path']==WORKFLOW and meta['run_attempt']==1,'scheduled main run required')


def fixed_metadata(meta):
    return {k:meta[k] for k in ('run_id','event','path','head_sha','head_branch','created_at','run_attempt')}


def hour_for(meta):
    from geo_obs_li_hourly import window
    return window(utc(meta['created_at']))


def alignment(li_doc,fci_doc,hour):
    stop=hour+gap.HOUR
    v3.require(li_doc['source']['query_start']==hour.isoformat() and
               li_doc['source']['query_end']==stop.isoformat() and
               fci_doc['source']['target_utc']==stop.isoformat(),'joint target mismatch')
    end=utc(fci_doc['source']['sensing_end'])
    delta=(end-stop).total_seconds()
    v3.require(-600<=delta<=0,'FCI/LI temporal mismatch')
    return delta


def fci_read(drive,root,run_id,archive):
    folder=trial.verified_child(drive,root,fci.name(run_id),True)
    raw=drive.read(trial.verified_child(drive,folder,'crop.npz'),fci.MAX_CROP)
    doc=archive.strict_json(drive.read(trial.verified_child(drive,folder,'receipt.json'),trial.CAP))
    fci.verify(raw,doc,run_id,archive)
    return doc


def joint_name(run_id):
    return 'li-fci-joint-'+run_id


def validate(doc,meta,hour,archive):
    body=dict(doc)
    supplied=body.pop('receipt_sha256')
    v3.require(set(body)=={'schema','scheduler','li','fci','alignment_seconds','operational',
                          'recurring_restore_verified'} and supplied==archive.sha(archive.canonical(body)) and
               doc['schema']==SCHEMA and doc['scheduler']==fixed_metadata(meta) and
               doc['operational'] is False and doc['recurring_restore_verified'] is False,
               'joint evidence identity')
    run_id=meta['run_id']
    evidence.validate(doc['li'],archive,run_id,run_id,hour)
    v3.require(alignment(doc['li'],doc['fci'],hour)==doc['alignment_seconds'],'alignment changed')


def publish(drive,root,meta,hour,archive,restore):
    require_scheduled_write(meta)
    run_id=meta['run_id']
    records=[]
    def verified(marker,source,replay):
        records.append(evidence.build(archive,run_id,run_id,hour,marker,source,replay))
    report=native.restore_native(drive,root,run_id,archive,restore,hour,verified)
    v3.require(report['strict_replay_verified'] and len(records)==1,'native LI incomplete')
    crop=fci_read(drive,root,run_id,archive)
    doc=dict(schema=SCHEMA,scheduler=fixed_metadata(meta),li=records[0],fci=crop,
             alignment_seconds=alignment(records[0],crop,hour),operational=False,
             recurring_restore_verified=False)
    doc['receipt_sha256']=archive.sha(archive.canonical(doc))
    validate(doc,meta,hour,archive)
    name=joint_name(run_id)
    folder=v3.check_item(drive.make_folder(root,name),root,name,True)
    v3.require(trial.verified_child(drive,root,name,True)==folder,'joint namespace')
    trial.publish(drive,folder,'evidence.json',archive.canonical(doc))
    return dict(state='JOINT_LI_FCI_EVIDENCE_PERSISTED',decoded_li_cycles=report['decoded_cycles'],
                alignment_seconds=doc['alignment_seconds'],event=meta['event'],
                operational=False,recurring_restore_verified=False)


def read(drive,root,meta,hour,archive):
    run_id=meta['run_id']
    folder=trial.verified_child(drive,root,joint_name(run_id),True)
    fid=trial.verified_child(drive,folder,'evidence.json')
    raw=drive.read(fid,trial.CAP)
    doc=archive.strict_json(raw)
    validate(doc,meta,hour,archive)
    v3.verify_remote(drive,fid,raw,trial.CAP)
    crop=fci_read(drive,root,run_id,archive)
    v3.require(crop==doc['fci'],'remote FCI receipt changed')
    ns=trial.verified_child(drive,root,trial.trial_name(run_id),True)
    marker=archive.strict_json(drive.read(trial.verified_child(drive,ns,'trial.json'),trial.CAP))
    v3.require(marker==doc['li']['marker'],'remote LI marker changed')
    capture=trial.verified_child(drive,ns,marker['source'],True)
    original=gap.signed_receipt(drive.read(trial.verified_child(drive,capture,'hourly-receipt.json'),
                                           archive.MAX_META),archive)
    v3.require(original==doc['li']['source'],'remote LI receipt changed')
    snapshot=drive.read(trial.verified_child(drive,capture,'snapshot.zip'),archive.MAX_TOTAL)
    v3.require(v3.digest(snapshot)==marker['snapshot_sha256'],'remote LI snapshot changed')
    return doc


def audit(drive,root,metadata_session,token,ids,start,end,head,archive,now):
    rows=[]
    rejected=0
    for run_id in ids:
        try:
            meta=run_info(run_id,metadata_session,token)
            hour,_=hour_for(meta)
            v3.require(meta['status']=='completed' and meta['conclusion']=='success','run not complete')
            doc=read(drive,root,meta,hour,archive)
            src=doc['li']['source']
            rows.append(dict(query_start=src['query_start'],query_end=src['query_end'],
                             started_utc=src['started_utc'],finished_utc=meta['updated_at'],
                             event=meta['event'],workflow_path=meta['path'],head_sha=meta['head_sha'],
                             run_attempt=meta['run_attempt'],run_id=run_id,conclusion=meta['conclusion'],
                             native_complete=True,independent_restore_verified=True,
                             evidence_readback_verified=True,historical=False))
        except Exception:
            rejected+=1
    result=recurrence.evaluate(start,end,now,rows,WORKFLOW,head)
    result['scheduler_metadata_independently_authenticated']=True
    result['rejected_runs']=rejected
    result['recurring_restore_verified']=result['input_acceptance_pass'] and rejected==0
    # Native LI + calibrated FCI crop only; never promote alerts.
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('prepare','publish','read','audit'))
    parser.add_argument('--run-id',action='append',required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--start-utc',type=gap.utc_hour)
    parser.add_argument('--end-utc',type=gap.utc_hour)
    parser.add_argument('--head-sha')
    a=parser.parse_args()
    if a.execute!=(a.mode=='publish') or (a.mode!='audit' and len(a.run_id)!=1):
        parser.error('publish only writes; one run per non-audit command')
    if a.mode=='audit' and (not a.start_utc or not a.end_utc or not a.head_sha or
                            not re.fullmatch(r'[0-9a-f]{40}',a.head_sha) or
                            not 1<=len(a.run_id)<=48 or len(set(a.run_id))!=len(a.run_id)):
        parser.error('audit requires explicit 24-hour bounds, head SHA and unique run IDs')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        import geo_obs_li_restore_check as restore
        token=os.getenv('GITHUB_TOKEN')
        with Session() as metadata:
            if a.mode=='prepare':
                meta=run_info(a.run_id[0],metadata,token)
                require_scheduled_write(meta)
                start,end=hour_for(meta)
                result=dict(state='JOINT_WINDOW_PREPARED',query_start=start.isoformat(),query_end=end.isoformat(),
                            event=meta['event'])
            else:
                root=archive_root(os.environ)
                store=GDriveStore()
                with Session() as session:
                    if a.mode=='audit':
                        result=audit(v3.Drive(ArchiveReadSession(store,session)),root,metadata,token,
                                     a.run_id,a.start_utc,a.end_utc,a.head_sha,archive,datetime.now(timezone.utc))
                    else:
                        meta=run_info(a.run_id[0],metadata,token)
                        hour,_=hour_for(meta)
                        if a.mode=='publish':
                            drive=evidence.EvidenceDrive(trial.CreateSession(store,session),root,joint_name(a.run_id[0]))
                            result=publish(drive,root,meta,hour,archive,restore)
                        else:
                            doc=read(v3.Drive(ArchiveReadSession(store,session)),root,meta,hour,archive)
                            result=dict(state='JOINT_INDEPENDENT_READBACK_PASS',alignment_seconds=doc['alignment_seconds'],
                                        event=meta['event'],operational=False,recurring_restore_verified=False)
    except Exception as exc:
        result=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False,
                    recurring_restore_verified=False)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 2 if result.get('state')=='UNKNOWN' or (a.mode=='audit' and not result['recurring_restore_verified']) else 0


if __name__=='__main__':
    raise SystemExit(main())
