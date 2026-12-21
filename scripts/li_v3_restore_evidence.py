"""Independent replay receipts: append-only separate private namespaces."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

import li_drive_reconcile_v3 as v3
import li_gap_recovery as gap
import li_v3_native_persist as native
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-v3-independent-evidence-v1'


def evidence_name(batch,run_id):
    v3.require(all(isinstance(x,str) and re.fullmatch(r'[0-9]{1,20}',x)
                   for x in (batch,run_id)),'numeric identity required')
    return 'li-v3-evidence-'+batch+'-'+run_id


class EvidenceDrive(v3.Drive):
    def __init__(self,session,root,name):
        super().__init__(session)
        self.root=v3.safe_id(root)
        self.name=name
        self.folder=None

    def make_folder(self,parent,name):
        v3.require(parent==self.root and name==self.name and self.folder is None,
                   'one new evidence namespace only')
        v3.require(self.find(parent,name) is None,'existing evidence preserved')
        item=super().make_folder(parent,name)
        self.folder=v3.check_item(item,parent,name,True)
        return item

    def upload(self,parent,name,data,mime):
        v3.require(self.folder is not None and parent==self.folder and
                   name=='evidence.json' and mime=='application/json' and
                   len(data)<=trial.CAP,'evidence-only write')
        v3.require(self.find(parent,name) is None,'existing evidence preserved')
        return super().upload(parent,name,data,mime)


def validate(doc,archive,batch,run_id,hour):
    v3.require(set(doc)=={'schema','batch','run_id','marker','source','replay',
                          'scheduled_execution_verified','operational','ledger_eligible',
                          'receipt_sha256'},'evidence schema')
    v3.require(doc['schema']==SCHEMA and doc['batch']==batch and doc['run_id']==run_id and
               all(doc[k] is False for k in ('scheduled_execution_verified','operational','ledger_eligible')),
               'evidence identity')
    for record in (doc,doc['source'],doc['replay']):
        body=dict(record)
        digest=body.pop('receipt_sha256')
        v3.require(archive.sha(archive.canonical(body))==digest,'receipt digest')
    m,s,r=doc['marker'],doc['source'],doc['replay']
    v3.require(m['schema']==native.SCHEMA and m['run_id']==run_id and m['complete'] is True and
               gap.CAPTURE.fullmatch(m['source']) and s['state']=='CAPTURE_RESTORED_COMPLETE' and
               r['state']=='RESTORED_REPLAY_MATCH' and
               s['sequence_native_complete'] is True and r['sequence_native_complete'] is True,
               'complete evidence required')
    v3.require(gap.utc_hour(s['query_start'])==hour and
               gap.utc_hour(s['query_end'])==hour+gap.HOUR,'hour mismatch')
    v3.require(m['receipt_sha256']==s['receipt_sha256'] and
               m['snapshot_sha256']==s['snapshot_sha256']==r['expected_archive_sha256'] and
               s['replay_receipt_sha256']==r['replay_receipt_sha256'] and
               s['catalogue_cycles']==s['decoded_cycles']==r['catalogue_cycles']==r['decoded_cycles'],
               'source/replay link mismatch')
    return doc


def build(archive,batch,run_id,hour,marker,source,replay):
    doc=dict(schema=SCHEMA,batch=batch,run_id=run_id,marker=marker,source=source,replay=replay,
             scheduled_execution_verified=False,operational=False,ledger_eligible=False)
    doc['receipt_sha256']=archive.sha(archive.canonical(doc))
    return validate(doc,archive,batch,run_id,hour)


def publish(drive,root,batch,run_id,hour,archive,restore):
    records=[]
    def verified(marker,source,replay):
        records.append(build(archive,batch,run_id,hour,marker,source,replay))
    report=native.restore_native(drive,root,run_id,archive,restore,hour,verified)
    v3.require(report['strict_replay_verified'] and len(records)==1,'native restore incomplete')
    name=evidence_name(batch,run_id)
    folder=v3.check_item(drive.make_folder(root,name),root,name,True)
    v3.require(trial.verified_child(drive,root,name,True)==folder,'namespace mismatch')
    trial.publish(drive,folder,'evidence.json',archive.canonical(records[0]))
    return dict(state='INDEPENDENT_EVIDENCE_PERSISTED',decoded_cycles=report['decoded_cycles'],
                operational=False,scheduled_execution_verified=False)


def read(drive,root,batch,run_id,hour,archive):
    folder=trial.verified_child(drive,root,evidence_name(batch,run_id),True)
    file=trial.verified_child(drive,folder,'evidence.json')
    raw=drive.read(file,trial.CAP)
    doc=validate(archive.strict_json(raw),archive,batch,run_id,hour)
    v3.verify_remote(drive,file,raw,trial.CAP)
    namespace=trial.verified_child(drive,root,trial.trial_name(run_id),True)
    marker=archive.strict_json(drive.read(trial.verified_child(drive,namespace,'trial.json'),trial.CAP))
    v3.require(marker==doc['marker'],'remote marker changed')
    capture=trial.verified_child(drive,namespace,marker['source'],True)
    original=gap.signed_receipt(drive.read(trial.verified_child(drive,capture,'hourly-receipt.json'),
                                           archive.MAX_META),archive)
    v3.require(original==doc['source'],'remote original changed')
    return dict(state='INDEPENDENT_EVIDENCE_READBACK_VERIFIED',
                decoded_cycles=doc['replay']['decoded_cycles'],
                operational=False,scheduled_execution_verified=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('publish','read'))
    parser.add_argument('--batch',required=True)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--hour-start',type=gap.utc_hour,required=True)
    parser.add_argument('--execute',action='store_true')
    a=parser.parse_args()
    if a.execute!=(a.mode=='publish'):
        parser.error('publish requires --execute; read forbids it')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        import geo_obs_li_restore_check as restore
        root=archive_root(os.environ)
        store=GDriveStore()
        name=evidence_name(a.batch,a.run_id)
        with Session() as session:
            if a.mode=='publish':
                drive=EvidenceDrive(trial.CreateSession(store,session),root,name)
                report=publish(drive,root,a.batch,a.run_id,a.hour_start,archive,restore)
            else:
                report=read(v3.Drive(ArchiveReadSession(store,session)),root,a.batch,a.run_id,a.hour_start,archive)
    except Exception as exc:
        report=dict(state='UNKNOWN',error_type=type(exc).__name__,operational=False,
                    scheduled_execution_verified=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 2 if report['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
