"""One-off three-runner live storage rehearsal, not a new satellite acquisition.

Reuses the exact certified CLOUD-05 historical archive in a disjoint namespace.
No provider credentials or production queue writes. Independent digest-only CAS.
"""
import argparse
import logging
import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import li_cloud_actions as actions
import li_cloud_queue as queue
import li_cloud_store as cloud
import li_gap_recovery as gap
from archive_store import GDriveStore
from li_cloud_drive_preflight import inspect_root
from geo_obs_li_equivalence import audit

START='2026-12-19T12:00:00+00:00'
RECEIPT='d577e10edb47f4a5ac5b69a05955f8b819831c155d9d1b021167110b3caa9d8f'
MARKER='d462be6a45b4d83e22d3d9700e2663460f4d75ce2096289e02df93970b5120a5'
SNAPSHOT='cb6cfe0bdafba4460d81c6f447ab138d782f2c68726e96cd7ffa599d78466ba2'
NAMESPACE='li-actions-smoke-v1'
TRIAL=cloud.digest(b'li-actions-smoke-v1:2026-12-19T12:00:00Z')


class ScopedStore:
    """Map all writes and reads to the independent rehearsal namespace."""
    def __init__(self,store):self.store=store
    def key(self,key):
        cloud.require(key==cloud.PREFIX or key.startswith(cloud.PREFIX+'/'),'unexpected namespace')
        return NAMESPACE+key[len(cloud.PREFIX):]
    def stat(self,key):return self.store.stat(self.key(key))
    def put(self,key,data):return self.store.put(self.key(key),data)
    def get(self,key):return self.store.get(self.key(key))
    def list(self,key):return self.store.list(self.key(key))


class Interrupted(Exception):pass


def stop_after_checkpoint_intent(journal):
    def prepare(parent,anchor):
        journal.prepare_checkpoint(parent,anchor)
        raise Interrupted('controlled checkpoint interruption')
    return prepare


def stop_after_hour_intent(journal):
    def prepare(marker):
        journal.prepare_hour(marker)
        raise Interrupted('controlled hour interruption')
    return prepare


def stage_one(store,journal,root):
    cloud.require(journal.state==actions.GENESIS and queue.head(store)==(0,None),
                  'smoke journal already used; do not reset')
    journal.update(trial=TRIAL)
    db=sqlite3.connect(':memory:')
    try:
        queue.init(db)
        start=gap.utc_hour(START)
        queue.seed(db,start,start+gap.HOUR,start+timedelta(hours=2))
        try:queue.checkpoint(store,db,(0,None),prepare=stop_after_checkpoint_intent(journal))
        except Interrupted:pass
        else:raise ValueError('controlled stop did not occur')
        cloud.require(queue.head(store)==(0,None) and journal.state['checkpoint'][0]==1,
                      'checkpoint intent not isolated')
    finally:db.close()
    return 'CHECKPOINT_INTENT_PERSISTED'


def stage_two(source,store,journal,root):
    cloud.require(journal.state['trial']==TRIAL and journal.state['anchor']==[0,None]
                  and journal.state['checkpoint'] is not None and journal.state['hour'] is None,
                  'first stage missing')
    anchor=actions.recover_checkpoint(store,journal,root)
    cloud.require(anchor[0]==1 and len(queue.load(store,anchor))==1,'cold checkpoint restore mismatch')
    restored=cloud.restore(source,START,RECEIPT,root,MARKER)
    cloud.require(restored['snapshot_sha256']==SNAPSHOT,'certified source mismatch')
    try:cloud.publish(store,root/restored['capture'],prepare=stop_after_hour_intent(journal))
    except Interrupted:pass
    else:raise ValueError('controlled stop did not occur')
    cloud.require(journal.state['hour']==MARKER and store.stat(cloud.marker_key(START,RECEIPT)) is None,
                  'hour intent not isolated')
    return 'COLD_CHECKPOINT_RECOVERED_HOUR_INTENT_PERSISTED'


def stage_three(store,journal,root,replay=audit):
    cloud.require(journal.state['trial']==TRIAL and journal.state['anchor'][0]==1
                  and journal.state['hour']==MARKER and journal.state['checkpoint'] is None,
                  'second stage missing')
    anchor=actions.recover_checkpoint(store,journal,root)
    db=sqlite3.connect(':memory:')
    try:
        queue.init(db)
        db.executemany('INSERT INTO cloud_hours VALUES(?,?,?,?,?)',queue.load(store,anchor));db.commit()
        actions.recover_hour(store,db,journal,root)
        cloud.require(queue.reconcile(db,store,root)=={START},'restored queue proof mismatch')
        cloud.require(journal.state['anchor'][0]==2 and journal.state['checkpoint'] is None
                      and journal.state['hour'] is None,'transaction not finalized')
        restored=cloud.restore(store,START,RECEIPT,root,MARKER)
        result=replay(root/restored['capture']/'snapshot.zip',SNAPSHOT)
        cloud.require(result['state']=='STRICT_REPLAY_MATCH' and result['decoded_cycles']==7
                      and result['max_absolute_difference_m']==0,'strict original replay required')
        proof=cloud.archive.canonical(dict(schema='li-actions-smoke-verification-v1',
            checkpoint_recovered=True,hour_recovered=True,source_snapshot_sha256=SNAPSHOT,
            original_receipt_sha256=RECEIPT,marker_sha256=MARKER,anchor=journal.state['anchor'],
            replay=result,operational=False,recurring_restore_verified=False,ledger_eligible=False))
        digest=cloud.digest(proof)
        cloud.put_checked(store,f'{cloud.PREFIX}/verifications/{digest}.json',proof,cloud.archive.MAX_META)
    finally:db.close()
    return 'COLD_HOUR_RECOVERED_STRICT_REPLAY_PASS'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    p.add_argument('stage',choices=['prepare','recover-checkpoint','recover-hour'])
    a=p.parse_args()
    if not a.execute:
        print('PREVIEW_ONLY');return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        cloud.require(os.environ.get('GITHUB_REPOSITORY')==actions.REPO
                      and os.environ.get('GITHUB_REF')=='refs/heads/geo-obs-li-actions-smoke'
                      and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch',
                      'isolated smoke dispatch required')
        with tempfile.TemporaryDirectory(prefix='li-smoke-') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir(mode=0o700)
            sessions=base/'sessions';sessions.mkdir(mode=0o700)
            source=GDriveStore(state_dir=sessions)
            inspect_root(source,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
            store=ScopedStore(source)
            journal=actions.Journal(actions.GitAnchor(os.environ.get('GH_TOKEN'),actions.SMOKE_REF))
            if a.stage=='prepare':result=stage_one(store,journal,root)
            elif a.stage=='recover-checkpoint':result=stage_two(source,store,journal,root)
            else:result=stage_three(store,journal,root)
        print(result);return 0
    except Exception as exc:
        print('SMOKE_BLOCKED '+type(exc).__name__);return 2

if __name__=='__main__':raise SystemExit(main())
