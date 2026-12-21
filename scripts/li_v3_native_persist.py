"""One explicitly authorized native LI acquisition and private Drive trial."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import li_drive_reconcile_v3 as v3
import li_gap_recovery as gap
import li_v3_persistence_trial as trial
from archive_store import GDriveStore
from li_v3_archive_auth import ArchiveReadSession, archive_root

SCHEMA='li-v3-native-persistence-v1'


def fetch_native(cat,native,collection,sequence):
    """Match exact catalogue IDs and MD5; bound streamed bytes, no retries."""
    plan=sequence.catalogue(cat.read_bytes())
    wanted={x['product']:x for x in plan['products']}
    products={}
    for product in collection.search(dtstart=datetime.fromisoformat(plan['query_start']),
                                     dtend=datetime.fromisoformat(plan['query_end'])):
        key=str(product)
        if key in wanted:
            v3.require(key not in products,'duplicate provider product')
            products[key]=product
    v3.require(set(products)==set(wanted),'catalogue/product mismatch')
    for key,entry in wanted.items():
        dest=native/(key+'.zip')
        v3.require(not dest.exists(),'existing native preserved')
        with tempfile.TemporaryDirectory(prefix='.native-',dir=native) as tmp:
            candidate=Path(tmp)/'product.zip'
            digest=hashlib.md5()
            total=0
            with products[key].open() as source,candidate.open('xb') as target:
                while data:=source.read(65536):
                    total+=len(data)
                    v3.require(total<=sequence.MAX_ZIP,'native byte cap')
                    digest.update(data)
                    target.write(data)
            v3.require(total>0 and digest.hexdigest()==entry['md5'],'catalogue MD5 mismatch')
            os.link(candidate,dest)
    return 0


def acquire(root,hourly,sequence,collection_factory,hour_start=None):
    def download(cat,native):
        return fetch_native(cat,native,collection_factory(),sequence)
    reference=None
    if hour_start is not None:
        gap.interval(hour_start,hour_start+gap.HOUR,datetime.now(timezone.utc))
        reference=hour_start+gap.HOUR+timedelta(minutes=5)
    result=hourly.run(root,live=True,download=download,now=reference)
    if hour_start is not None:
        v3.require(result.get('query_start')==hour_start.isoformat() and
                   result.get('query_end')==(hour_start+gap.HOUR).isoformat(),'selected hour mismatch')
    candidates=list(root.glob('capture-*'))
    v3.require(len(candidates)==1,'expected one isolated capture')
    return candidates[0],result


def write_native(drive,root,run_id,source,archive):
    raw=archive.read_bounded(source/'hourly-receipt.json',archive.MAX_META)
    receipt=gap.signed_receipt(raw,archive)
    complete=receipt['state']=='CAPTURE_RESTORED_COMPLETE'
    snapshot=source/'snapshot.zip'
    checked=gap.verify_complete(source,receipt,archive) if complete else None
    if not complete and snapshot.exists():
        info=archive.verify(snapshot)
        v3.require(info['archive_sha256']==receipt['snapshot_sha256'],'partial snapshot mismatch')
    name=trial.trial_name(run_id)
    parent=drive.metadata(root)
    v3.require(parent['id']==root and parent['mimeType']==v3.FOLDER and
               parent.get('trashed') is False,'invalid archive root')
    ns=v3.check_item(drive.make_folder(root,name),root,name,True)
    v3.require(trial.verified_child(drive,root,name,True)==ns,'namespace mismatch')
    if complete:
        report=v3.reconcile(drive,ns,source,archive,True)
        v3.require(report['state']=='REMOTE_BYTE_RESTORE_VERIFIED' and
                   report['snapshot_sha256']==checked and
                   all(x['state']=='UPLOADED_VERIFIED' for x in report['files']),'native persistence failed')
    else:
        folder=v3.check_item(drive.make_folder(ns,source.name),ns,source.name,True)
        for file,mime,cap in [('hourly-receipt.json','application/json',archive.MAX_META),
                              ('snapshot.zip','application/zip',archive.MAX_TOTAL)]:
            if file=='snapshot.zip' and not snapshot.exists():
                continue
            data=archive.read_bounded(source/file,cap)
            item=drive.upload(folder,file,data,mime)
            file_id=v3.check_item(item,folder,file)
            v3.require(trial.verified_child(drive,folder,file)==file_id,'partial object identity')
            v3.verify_remote(drive,file_id,data,cap)
    marker=dict(schema=SCHEMA,run_id=run_id,source=source.name,
                complete=complete,receipt_sha256=receipt['receipt_sha256'],
                snapshot_sha256=receipt.get('snapshot_sha256'))
    trial.publish(drive,ns,'trial.json',trial.canonical(marker))
    return dict(schema=SCHEMA,state='NATIVE_WRITE_VERIFIED' if complete else 'NATIVE_INCOMPLETE_PRESERVED',
                catalogue_cycles=receipt.get('catalogue_cycles'),decoded_cycles=receipt.get('decoded_cycles'),
                complete_capture_written=complete,original_receipt_preserved=True,
                acquisition_attempted=receipt.get('acquisition_attempted') is True,
                error_type=receipt.get('error_type') or receipt.get('acquisition_error_type'),
                operational=False,ledger_eligible=False,recurring_restore_verified=False)


def restore_native(drive,root,run_id,archive,restore,expected_hour=None,on_verified=None):
    ns=trial.verified_child(drive,root,trial.trial_name(run_id),True)
    marker=archive.strict_json(drive.read(trial.verified_child(drive,ns,'trial.json'),trial.CAP))
    v3.require(set(marker)=={'schema','run_id','source','complete','receipt_sha256','snapshot_sha256'}
               and marker['schema']==SCHEMA and marker['run_id']==run_id and
               type(marker['complete']) is bool,'native marker mismatch')
    v3.require(gap.CAPTURE.fullmatch(marker['source']),'capture identity')
    with tempfile.TemporaryDirectory(prefix='li-v3-native-restore-') as tmp:
        stage=Path(tmp)
        if marker['complete']:
            local=trial.stage_capture(drive,ns,marker['source'],stage,archive)
            r=gap.signed_receipt(archive.read_bounded(local/'hourly-receipt.json',archive.MAX_META),archive)
            v3.require(r['receipt_sha256']==marker['receipt_sha256'] and
                       r['snapshot_sha256']==marker['snapshot_sha256'],'marker/hash mismatch')
            if expected_hour is not None:
                v3.require(r['query_start']==expected_hour.isoformat() and
                           r['query_end']==(expected_hour+gap.HOUR).isoformat(),'restored hour mismatch')
            result=restore.restore_check(local/'snapshot.zip',marker['snapshot_sha256'],stage/'replay-journal')
            v3.require(result['state']=='RESTORED_REPLAY_MATCH','independent strict replay mismatch')
            if on_verified is not None:
                on_verified(marker,r,result)
        else:
            folder=trial.verified_child(drive,ns,marker['source'],True)
            r=gap.signed_receipt(drive.read(trial.verified_child(drive,folder,'hourly-receipt.json'),
                                             archive.MAX_META),archive)
            v3.require(r['receipt_sha256']==marker['receipt_sha256'] and
                       r.get('snapshot_sha256')==marker['snapshot_sha256'],'partial receipt mismatch')
            if expected_hour is not None:
                v3.require(r['query_start']==expected_hour.isoformat() and
                           r['query_end']==(expected_hour+gap.HOUR).isoformat(),'restored hour mismatch')
            if marker['snapshot_sha256'] is not None:
                snapshot=stage/'snapshot.zip'
                snapshot.write_bytes(drive.read(trial.verified_child(drive,folder,'snapshot.zip'),archive.MAX_TOTAL))
                v3.require(archive.verify(snapshot)['archive_sha256']==marker['snapshot_sha256'],'partial archive mismatch')
    return dict(schema=SCHEMA,state='NATIVE_INDEPENDENT_RESTORE_VERIFIED' if marker['complete'] else 'INCOMPLETE_RECEIPT_RESTORED',
                original_receipt_restored=True,complete_capture_restored=marker['complete'],
                strict_replay_verified=marker['complete'],catalogue_cycles=r.get('catalogue_cycles'),
                decoded_cycles=r.get('decoded_cycles'),operational=False,
                ledger_eligible=False,recurring_restore_verified=False)


def provider_collection():
    import eumdac
    from eumdac.token import Creds, OAuth2Token
    from importlib.metadata import version
    v3.require(version('eumdac')=='4.0.0','EUMDAC version mismatch')
    user,password=os.getenv('EUMDAC_USER'),os.getenv('EUMDAC_PW')
    v3.require(bool(user and password),'provider credentials unavailable')
    token=OAuth2Token().set_credentials(Creds(user=user,pw=password))
    return eumdac.DataStore(token).get_collection('EO:EUM:DAT:0691')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('write','restore'))
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--hour-start',type=gap.utc_hour,help='explicit mature UTC hour; historical, not scheduled evidence')
    parser.add_argument('--queue-root',type=Path,help='existing private V2.1 queue; restore only')
    a=parser.parse_args()
    if a.execute!=(a.mode=='write'):
        parser.error('write requires explicit --execute; restore forbids it')
    if a.queue_root is not None and a.mode!='restore':
        parser.error('queue acknowledgement requires independent restore')
    try:
        from requests import Session
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
        import geo_obs_li_archive as archive
        import geo_obs_li_hourly as hourly
        import geo_obs_li_restore_check as restore
        import geo_obs_li_sequence as sequence
        root=archive_root(os.environ)
        store=GDriveStore()
        with Session() as session:
            if a.mode=='write':
                drive=trial.NewNamespace(trial.CreateSession(store,session),root,trial.trial_name(a.run_id))
                with tempfile.TemporaryDirectory(prefix='li-v3-native-acquire-') as tmp:
                    source,_=acquire(Path(tmp),hourly,sequence,provider_collection,a.hour_start)
                    report=write_native(drive,root,a.run_id,source,archive)
            else:
                drive=v3.Drive(ArchiveReadSession(store,session))
                if a.queue_root is None:
                    report=restore_native(drive,root,a.run_id,archive,restore,a.hour_start)
                else:
                    from li_v3_cloud_queue import queue_restore
                    report=queue_restore(a.queue_root.expanduser(),drive,root,a.run_id,archive,restore,a.hour_start)
    except Exception as exc:
        report=dict(schema=SCHEMA,state='UNKNOWN',error_type=type(exc).__name__,
                    operational=False,ledger_eligible=False,recurring_restore_verified=False)
    print(json.dumps(report,indent=2,allow_nan=False))
    return 2 if report['state']=='UNKNOWN' else 0


if __name__=='__main__':
    raise SystemExit(main())
