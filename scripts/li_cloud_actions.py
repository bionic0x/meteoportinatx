"""Ephemeral-runner LI orchestration, with independent digest-only GitHub CAS.

No scheduler activation here. All writers must share one Actions concurrency
group; the Mac must be retired as primary before the same hours are acquired.
"""
import argparse
import base64
import logging
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler

import li_cloud_acquire as acquisition
import li_cloud_queue as queue
import li_cloud_store as cloud
import li_cloud_worker_plan as planner
import li_gap_recovery as gap
from archive_store import GDriveStore
from li_cloud_drive_preflight import inspect_root

REPO='bionic0x/meteoportinatx'
REF='li-cloud-actions-anchor-v1'
SMOKE_REF='li-cloud-actions-smoke-anchor-v1'
API=f'https://api.github.com/repos/{REPO}/contents/anchor.json'
HEX=re.compile(r'[a-f0-9]{64}')
GENESIS=dict(schema='li-actions-anchor-v1',revision=0,anchor=[0,None],
             checkpoint=None,hour=None,trial=None)
MAX_JOURNAL=8192


def check_digest(value):
    cloud.require(isinstance(value,str) and HEX.fullmatch(value),'invalid digest')


def check_anchor(a):
    cloud.require(isinstance(a,list) and len(a)==2 and type(a[0]) is int
                  and 0<=a[0]<=queue.MAX_ROWS,'invalid anchor')
    if a[0]:check_digest(a[1])
    else:cloud.require(a[1] is None,'invalid genesis')


def validate(s):
    cloud.require(isinstance(s,dict) and set(s)==set(GENESIS)
                  and s['schema']==GENESIS['schema']
                  and type(s['revision']) is int and s['revision']>=0,'journal schema')
    check_anchor(s['anchor'])
    if s['checkpoint'] is not None:
        check_anchor(s['checkpoint'])
        cloud.require(s['checkpoint'][0]==s['anchor'][0]+1,'checkpoint successor mismatch')
    if s['hour'] is not None:check_digest(s['hour'])
    if s['trial'] is not None:check_digest(s['trial'])
    else:cloud.require(s['anchor']==[0,None] and s['checkpoint'] is None and s['hour'] is None,'unbound trial')
    return s


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class GitAnchor:
    """Contents API optimistic blob-SHA update; no force pushes or PAT."""
    def __init__(self,token,ref=REF):
        cloud.require(bool(token),'GitHub job token required')
        cloud.require(ref in (REF,SMOKE_REF),'unexpected anchor branch')
        self.token=token
        self.ref=ref

    def request(self,method,body=None):
        url=API+('?ref='+self.ref if method=='GET' else '')
        raw=None if body is None else cloud.archive.canonical(body)
        req=Request(url,data=raw,method=method,headers={
            'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json',
            'Content-Type':'application/json','X-GitHub-Api-Version':'2022-11-28'})
        with build_opener(NoRedirect()).open(req,timeout=30) as res:
            data=res.read(65537)
        cloud.require(len(data)<=65536,'GitHub response cap')
        return cloud.archive.strict_json(data)

    def read(self):
        meta=self.request('GET')
        cloud.require(meta.get('encoding')=='base64' and meta.get('type')=='file'
                      and 0<meta['size']<=MAX_JOURNAL
                      and re.fullmatch(r'[a-f0-9]{40}',meta['sha']),'invalid anchor file')
        raw=base64.b64decode(meta['content'])
        cloud.require(len(raw)==meta['size'],'anchor size mismatch')
        return meta['sha'],validate(cloud.archive.strict_json(raw))

    def cas(self,sha,state):
        raw=cloud.archive.canonical(validate(state))
        cloud.require(len(raw)<=MAX_JOURNAL,'anchor size cap')
        self.request('PUT',dict(message='LI cloud digest checkpoint',
            branch=self.ref,sha=sha,content=base64.b64encode(raw).decode('ascii')))
        _,actual=self.read()
        cloud.require(actual==state,'anchor CAS readback mismatch')


class Journal:
    def __init__(self,backend):
        self.backend=backend
        self.sha,self.state=backend.read()
        validate(self.state)

    def update(self,**changes):
        state=dict(self.state,**changes)
        state['revision']+=1
        self.backend.cas(self.sha,state)
        self.sha,self.state=self.backend.read()
        cloud.require(self.state==state,'concurrent anchor update')

    def prepare_checkpoint(self,parent,anchor):
        cloud.require(list(parent)==self.state['anchor'] and self.state['checkpoint'] is None,
                      'checkpoint intent conflict')
        self.update(checkpoint=list(anchor))

    def finish_checkpoint(self,anchor):
        cloud.require(list(anchor)==self.state['checkpoint'],'unexpected committed checkpoint')
        self.update(anchor=list(anchor),checkpoint=None)

    def prepare_hour(self,marker):
        cloud.require(self.state['hour'] is None and self.state['checkpoint'] is None,
                      'unfinished transaction')
        self.update(hour=marker)


def recover_checkpoint(store,journal,root):
    state=journal.state
    parent=tuple(state['anchor'])
    target=state['checkpoint']
    if target is None:
        cloud.require(queue.head(store)==parent,'unattested remote checkpoint')
        return parent
    target=tuple(target)
    raw=cloud.readback(store,cloud.object_key(target[1]),target[1],cloud.archive.MAX_META)
    m=cloud.archive.strict_json(raw)
    cloud.require(m['schema']=='li-cloud-checkpoint-v1' and m['generation']==target[0]
                  and m['parent_sha256']==parent[1] and m['operational'] is False,
                  'checkpoint intent disagrees')
    head=queue.head(store)
    cloud.require(head in (parent,target),'remote checkpoint conflict')
    # Verify intended state before publishing its marker.
    data=cloud.archive.strict_json(cloud.readback(store,cloud.object_key(m['state_sha256']),
                          m['state_sha256'],queue.MAX_STATE))
    cloud.require(data['schema']=='li-cloud-queue-v1','queue schema')
    queue.validate(data['rows'])
    for start,_,_,receipt,marker in data['rows']:
        if receipt is not None:queue.verify_proof(store,start,receipt,marker,root)
    if head==parent:
        cloud.put_checked(store,queue.marker_path(target[0]),raw,cloud.archive.MAX_META)
    cloud.require(queue.head(store)==target and queue.load(store,target)==data['rows'],
                  'checkpoint recovery readback mismatch')
    journal.finish_checkpoint(target)
    return target


def commit(store,db,journal):
    parent=tuple(journal.state['anchor'])
    result=queue.checkpoint(store,db,parent,prepare=journal.prepare_checkpoint)
    journal.finish_checkpoint(result)
    return result


def recover_hour(store,db,journal,root):
    h=journal.state['hour']
    if h is None:return
    raw=cloud.readback(store,cloud.object_key(h),h,cloud.archive.MAX_META)
    m=cloud.archive.strict_json(raw)
    start=m['query_start'];receipt=m['receipt_sha256']
    cloud.require(m['schema']=='li-cloud-capture-v1' and m['operational'] is False
                  and m['ledger_eligible'] is False and m['recurring_restore_verified'] is False,
                  'hour intent schema')
    current=db.execute('SELECT receipt,marker FROM cloud_hours WHERE start=?',(start,)).fetchone()
    cloud.require(current in ((None,None),(receipt,h)),'untracked or conflicting hour intent')
    key=cloud.marker_key(start,receipt)
    prefix,name=key.rsplit('/',1)
    cloud.require(store.list(prefix) in ([],[name]),'conflicting hour marker inventory')
    cloud.put_checked(store,key,raw,cloud.archive.MAX_META)
    queue.acknowledge(db,store,start,receipt,h,root)
    if current==(None,None):commit(store,db,journal)
    journal.update(hour=None)


def preserve_attempt(store,root):
    """Bounded private manifest of completed local files, including partials."""
    files={};total=0
    for p in sorted(root.rglob('*')):
        cloud.require(not p.is_symlink(),'unexpected symlink in attempt')
        if not p.is_file():continue
        rel=p.relative_to(root).as_posix()
        if p.name=='hourly.lock':continue
        # Empty interrupted files are not original products; record their existence.
        if p.stat().st_size==0:
            cloud.require(len(files)<64,'attempt file count cap')
            files[rel]=dict(sha256=cloud.digest(b''),bytes=0,empty=True)
            continue
        cloud.require(len(files)<64,'attempt file count cap')
        cap=cloud.archive.MAX_TOTAL if p.name=='snapshot.zip' else (
            cloud.archive.MAX_NATIVE if p.suffix=='.zip' else cloud.archive.MAX_META)
        raw=cloud.archive.read_bounded(p,cap);total+=len(raw)
        cloud.require(total<=2*cloud.archive.MAX_TOTAL+64*cloud.archive.MAX_META,'attempt size cap')
        h=cloud.digest(raw);cloud.put_checked(store,cloud.object_key(h),raw,cap)
        files[rel]=dict(sha256=h,bytes=len(raw))
    raw=cloud.archive.canonical(dict(schema='li-actions-attempt-v1',files=files,operational=False))
    h=cloud.digest(raw)
    cloud.put_checked(store,f'{cloud.PREFIX}/attempts/{h}.json',raw,cloud.archive.MAX_META)


def acquire_one(store,db,journal,root,start,now,acquire=acquisition.run):
    hour=gap.utc_hour(start)
    prefix=f'{cloud.PREFIX}/hours/{hour:%Y/%m/%d/%H}'
    cloud.require(not store.list(prefix),'unattested existing hour marker')
    with tempfile.TemporaryDirectory(prefix='attempt-',dir=root) as tmp:
        private=Path(tmp)
        try:
            result=acquire(private,hour,now,True)
        finally:
            # Best effort on normal exceptions, not guaranteed if runner is killed.
            preserve_attempt(store,private)
        if result.get('state')!='CAPTURE_RESTORED_COMPLETE':
            queue.fail(db,start,now);commit(store,db,journal)
            return False
        cloud.require(result.get('acquisition_attempted') is True
                      and result.get('acquisition_exit_code')==0,'live acquisition required')
        window=gap.plan(private,hour,hour+gap.HOUR,now,cloud.archive)['windows'][0]
        matches=[a for a in window['attempts'] if a.get('archive_verified')
                 and a.get('receipt_sha256')==result['receipt_sha256']]
        cloud.require(len(matches)==1,'unique verified capture required')
        published=cloud.publish(store,private/matches[0]['capture'],prepare=journal.prepare_hour)
        cloud.require(journal.state['hour']==published['marker_sha256'],'hour intent missing')
        recover_hour(store,db,journal,root)
        return True


def run(store,backend,root,epoch,end,clock,acquire=acquisition.run,acquired=None):
    root=cloud.archive.private_path(root)
    cloud.require(root.is_dir() and not any(root.iterdir()),'fresh private scratch required')
    now=clock()
    cloud.require(epoch<end and end-epoch<=timedelta(days=7)
                  and epoch+gap.HOUR+timedelta(minutes=5)<=now<end+timedelta(hours=1),
                  'trial outside approved time')
    journal=Journal(backend)
    trial=cloud.digest(cloud.archive.canonical(dict(epoch=epoch.isoformat(),end=end.isoformat())))
    if journal.state['trial'] is None:
        cloud.require(queue.head(store)==(0,None),'genesis conflict')
        journal.update(trial=trial)
    cloud.require(journal.state['trial']==trial,'trial identity changed; explicit migration required')
    anchor=recover_checkpoint(store,journal,root)
    db=sqlite3.connect(':memory:')
    try:
        queue.init(db)
        if anchor[0]:
            db.executemany('INSERT INTO cloud_hours VALUES(?,?,?,?,?)',queue.load(store,anchor));db.commit()
        recover_hour(store,db,journal,root)
        verified=queue.reconcile(db,store,root)
        # Clamp the planning clock to the final permitted mature hour.
        planning=lambda:min(clock(),end+timedelta(minutes=5))
        plan=planner.plan(db,epoch,planning(),verified)
        def record(start,role):
            if acquired is not None:
                receipt,marker=db.execute('SELECT receipt,marker FROM cloud_hours WHERE start=?',(start,)).fetchone()
                check_digest(receipt);check_digest(marker)
                acquired.append(dict(start=start,role=role,receipt_sha256=receipt,marker_sha256=marker))
        if plan['discovered']:commit(store,db,journal)
        if plan['latest_action']=='WAIT_BACKOFF':return 'LATEST_BACKOFF'
        if plan['latest_action']=='ACQUIRE_LATEST':
            current=planner.plan(db,epoch,planning(),verified)
            if current['latest']!=plan['latest']:
                commit(store,db,journal)
                return 'REPLAN_REQUIRED'
            if clock()>=end+timedelta(hours=1):return 'TRIAL_EXPIRED'
            if not acquire_one(store,db,journal,root,plan['latest'],clock(),acquire):
                return 'LATEST_INCOMPLETE'
            record(plan['latest'],'LATEST')
        verified=queue.reconcile(db,store,root)
        candidate=planner.authorize_backfill(db,epoch,planning(),plan,verified)
        # authorize_backfill can discover rows at rollover; persist those too.
        if queue.load(store,tuple(journal.state['anchor']))!=queue.rows(db):
            commit(store,db,journal)
        if candidate and clock()<end+timedelta(hours=1):
            if not acquire_one(store,db,journal,root,candidate,clock(),acquire):
                return 'BACKFILL_INCOMPLETE'
            record(candidate,'BACKFILL')
        return 'CYCLE_COMPLETE'
    finally:db.close()


def settle_existing(store,backend,root,epoch,end):
    """Repair only pre-existing authenticated intents, even after trial expiry.

    No acquisition, seeding, backfill, trial creation, or scheduler mutation.
    The same single-writer concurrency contract applies as for a live tick.
    """
    root=cloud.archive.private_path(root)
    cloud.require(root.is_dir() and not any(root.iterdir()),'fresh private scratch required')
    cloud.require(epoch<end and end-epoch<=timedelta(days=7)
                  and gap.utc_hour(epoch.isoformat())==epoch
                  and gap.utc_hour(end.isoformat())==end,'invalid trial bounds')
    journal=Journal(backend)
    trial=cloud.digest(cloud.archive.canonical(dict(epoch=epoch.isoformat(),end=end.isoformat())))
    cloud.require(journal.state['trial']==trial,'existing approved trial required')
    anchor=recover_checkpoint(store,journal,root)
    db=sqlite3.connect(':memory:')
    try:
        queue.init(db)
        if anchor[0]:
            data=queue.load(store,anchor)
            cloud.require(all(epoch<=gap.utc_hour(r[0])<end for r in data),'queue outside trial')
            db.executemany('INSERT INTO cloud_hours VALUES(?,?,?,?,?)',data);db.commit()
        recover_hour(store,db,journal,root)
        verified=queue.reconcile(db,store,root)
        cloud.require(journal.state['checkpoint'] is None and journal.state['hour'] is None
                      and queue.head(store)==tuple(journal.state['anchor']),'unsettled recovery')
        return dict(state='EXISTING_INTENTS_SETTLED',generation=journal.state['anchor'][0],
                    verified_hours=len(verified),operational=False,
                    recurring_restore_verified=False,ledger_eligible=False)
    finally:db.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    p.add_argument('--recover-only',action='store_true',help='repair existing authenticated intents without acquisition')
    a=p.parse_args()
    if a.execute and a.recover_only:p.error('choose acquisition or recovery only')
    if not (a.execute or a.recover_only):
        print('PREVIEW_ONLY');return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        cloud.require(os.environ.get('GITHUB_REPOSITORY')==REPO
                      and os.environ.get('LI_ACTIONS_APPROVED')=='yes'
                      and os.environ.get('LI_CUTOVER_CONFIRMED')=='yes','approval missing')
        epoch=gap.utc_hour(os.environ['LI_CUTOVER_UTC']);end=gap.utc_hour(os.environ['LI_TRIAL_END_UTC'])
        with tempfile.TemporaryDirectory(prefix='li-actions-') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir(mode=0o700)
            sessions=base/'sessions';sessions.mkdir(mode=0o700)
            home=base/'home';home.mkdir(mode=0o700);os.environ['HOME']=str(home)
            store=GDriveStore(state_dir=sessions)
            inspect_root(store,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
            run_id=os.environ.get('GITHUB_RUN_ID','');attempt=os.environ.get('GITHUB_RUN_ATTEMPT','')
            commit_sha=os.environ.get('GITHUB_SHA','')
            cloud.require(re.fullmatch(r'[0-9]{1,20}',run_id) and re.fullmatch(r'[0-9]{1,10}',attempt)
                          and re.fullmatch(r'[a-f0-9]{40}',commit_sha),'missing Actions provenance')
            backend=GitAnchor(os.environ.get('GH_TOKEN'))
            if a.recover_only:
                cloud.require(os.environ.get('GITHUB_REF')=='refs/heads/main'
                              and os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch',
                              'explicit manual main recovery required')
                report=settle_existing(store,backend,root,epoch,end)
                print(report['state'],report['generation'],report['verified_hours'])
                return 0
            started=datetime.now(timezone.utc).isoformat()
            acquired=[]
            result=run(store,backend,root,epoch,end,lambda:datetime.now(timezone.utc),acquired=acquired)
            _,state=backend.read()
            receipt=cloud.archive.canonical(dict(schema='li-actions-tick-v2',state=result,
                started_utc=started,finished_utc=datetime.now(timezone.utc).isoformat(),
                run_id=run_id,run_attempt=attempt,commit_sha=commit_sha,anchor=state['anchor'],
                event=os.environ.get('GITHUB_EVENT_NAME'),acquired=acquired,
                operational=False,recurring_restore_verified=False,ledger_eligible=False))
            h=cloud.digest(receipt)
            cloud.put_checked(store,f'{cloud.PREFIX}/ticks/{run_id}-{attempt}-{h}.json',receipt,cloud.archive.MAX_META)
            # Only the immutable digest is handed to the independent verifier.
            if os.environ.get('GITHUB_OUTPUT'):
                with open(os.environ['GITHUB_OUTPUT'],'a') as out:out.write('tick_sha256='+h+'\n')
        print(result)
        return 0 if result in ('CYCLE_COMPLETE','LATEST_BACKOFF') else 2
    except Exception as exc:
        print('ACTIONS_LI_BLOCKED '+type(exc).__name__);return 2

if __name__=='__main__':raise SystemExit(main())
