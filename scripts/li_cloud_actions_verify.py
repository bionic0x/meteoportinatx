"""Independent scientific replay of the exact captures newly acquired by one tick.

No acquisition or queue mutation. Private output is not proof of completed
scheduled execution until an external audit checks final GitHub run metadata.
"""
import argparse
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, build_opener

import li_cloud_actions as actions
import li_cloud_queue as queue
import li_cloud_store as cloud
import li_gap_recovery as gap
from archive_store import GDriveStore
from geo_obs_li_equivalence import audit
from geo_obs_li_hourly import window
from li_cloud_drive_preflight import inspect_root

WORKFLOW='.github/workflows/geo-obs-li-cloud-actions.yml'


def utc(value):
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    cloud.require(dt.utcoffset()==gap.HOUR*0,'UTC timestamp required')
    return dt


def run_metadata(run_id,attempt,token):
    cloud.require(re.fullmatch(r'[0-9]{1,20}',run_id) and re.fullmatch(r'[0-9]{1,10}',attempt),
                  'run identity')
    url=f'https://api.github.com/repos/{actions.REPO}/actions/runs/{run_id}'
    req=Request(url,headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+token})
    with build_opener(actions.NoRedirect()).open(req,timeout=30) as res:
        raw=res.read(262145)
    cloud.require(len(raw)<=262144,'metadata cap')
    r=cloud.archive.strict_json(raw)
    cloud.require(str(r['id'])==run_id and str(r['run_attempt'])==attempt
                  and r['repository']['full_name']==actions.REPO
                  and r['head_branch']=='main' and r['path'].split('@',1)[0]==WORKFLOW
                  and r['event'] in ('schedule','workflow_dispatch')
                  and re.fullmatch(r'[a-f0-9]{40}',r['head_sha']),'scheduler identity mismatch')
    utc(r['created_at'])
    return {k:r[k] for k in ('id','run_attempt','event','head_branch','head_sha','created_at','status','conclusion')}


def verify(store,backend,root,run_id,attempt,digest,meta,replay=audit,now=None):
    actions.check_digest(digest)
    root=cloud.archive.private_path(root)
    cloud.require(root.is_dir() and not any(root.iterdir()),'fresh verifier root required')
    raw=cloud.readback(store,f'{cloud.PREFIX}/ticks/{run_id}-{attempt}-{digest}.json',
                       digest,cloud.archive.MAX_META)
    tick=cloud.archive.strict_json(raw)
    cloud.require(tick['schema']=='li-actions-tick-v2' and tick['run_id']==run_id
                  and tick['run_attempt']==attempt and tick['commit_sha']==meta['head_sha']
                  and tick['event']==meta['event'] and tick['state'] in ('CYCLE_COMPLETE','LATEST_BACKOFF')
                  and tick['operational'] is False and tick['ledger_eligible'] is False
                  and tick['recurring_restore_verified'] is False,'tick identity mismatch')
    now=now or datetime.now(timezone.utc)
    created=utc(meta['created_at']);begun=utc(tick['started_utc']);finished=utc(tick['finished_utc'])
    cloud.require(created<=begun<=finished<=now,'tick timing mismatch')
    journal=actions.Journal(backend)
    anchor=tuple(tick['anchor'])
    actions.check_anchor(tick['anchor'])
    cloud.require(journal.state['anchor']==tick['anchor'] and journal.state['checkpoint'] is None
                  and journal.state['hour'] is None and queue.head(store)==anchor,'journal changed')
    data={r[0]:r for r in queue.load(store,anchor)}
    fresh=tick['acquired']
    cloud.require(isinstance(fresh,list) and len(fresh)<=2,'acquisition count')
    seen=set();roles=set();results=[]
    expected_start,_=window(created)
    for entry in fresh:
        start=entry['start'];role=entry['role']
        cloud.require(start not in seen and role not in roles and role in ('LATEST','BACKFILL'),
                      'duplicate or invalid acquisition')
        seen.add(start);roles.add(role)
        receipt=entry['receipt_sha256'];marker=entry['marker_sha256']
        actions.check_digest(receipt);actions.check_digest(marker)
        cloud.require(start in data and data[start][3:]==[receipt,marker],'queue proof mismatch')
        with tempfile.TemporaryDirectory(prefix='verify-hour-',dir=root) as tmp:
            dest=Path(tmp)
            restored=cloud.restore(store,start,receipt,dest,marker)
            folder=dest/restored['capture']
            source=gap.signed_receipt(cloud.archive.read_bounded(folder/'hourly-receipt.json',
                                      cloud.archive.MAX_META),cloud.archive)
            cloud.require(source.get('mode')=='LIVE_EXPLICIT' and source.get('acquisition_attempted') is True
                          and source.get('acquisition_exit_code')==0,'new live acquisition required')
            hour=gap.utc_hour(start)
            source_start=utc(source['started_utc']);source_end=utc(source['finished_utc'])
            cloud.require(max(begun,hour+gap.HOUR)<=source_start<=source_end<=finished,
                          'acquisition did not occur within this tick')
            snapshot=restored['snapshot_sha256']
            checked=replay(folder/'snapshot.zip',snapshot)
            cloud.require(checked['state']=='STRICT_REPLAY_MATCH'
                          and checked['archive_sha256']==snapshot
                          and checked['decoded_cycles']==source['decoded_cycles']
                          and checked['sequence_native_complete'] is True,'strict replay mismatch')
            candidate=(meta['event']=='schedule' and attempt=='1' and role=='LATEST'
                       and hour==expected_start)
            results.append(dict(start=start,role=role,receipt_sha256=receipt,marker_sha256=marker,
                snapshot_sha256=snapshot,started_utc=source['started_utc'],finished_utc=source['finished_utc'],
                scheduled_candidate=candidate,replay=checked))
    proof=dict(schema='li-actions-independent-tick-v1',tick_sha256=digest,scheduler=meta,
        verified_utc=now.isoformat(),captures=results,operational=False,
        recurring_restore_verified=False,ledger_eligible=False)
    raw=cloud.archive.canonical(proof);h=cloud.digest(raw)
    cloud.put_checked(store,f'{cloud.PREFIX}/tick-verifications/{run_id}-{attempt}-{h}.json',raw,
                      cloud.archive.MAX_META)
    return proof


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args()
    if not a.execute:
        print('PREVIEW_ONLY');return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        cloud.require(os.environ.get('GITHUB_REPOSITORY')==actions.REPO
                      and os.environ.get('GITHUB_REF')=='refs/heads/main'
                      and os.environ.get('LI_ACTIONS_APPROVED')=='yes','approved main verification required')
        run_id=os.environ['GITHUB_RUN_ID'];attempt=os.environ['GITHUB_RUN_ATTEMPT']
        token=os.environ['GH_TOKEN'];digest=os.environ['TICK_SHA256']
        meta=run_metadata(run_id,attempt,token)
        cloud.require(meta['head_sha']==os.environ['GITHUB_SHA'],'workflow head mismatch')
        with tempfile.TemporaryDirectory(prefix='li-actions-verify-') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir(mode=0o700)
            sessions=base/'sessions';sessions.mkdir(mode=0o700)
            store=GDriveStore(state_dir=sessions)
            inspect_root(store,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
            result=verify(store,actions.GitAnchor(token),root,run_id,attempt,digest,meta)
        print('INDEPENDENT_TICK_REPLAY_PASS',len(result['captures']))
        return 0
    except Exception as exc:
        print('INDEPENDENT_TICK_BLOCKED '+type(exc).__name__);return 2

if __name__=='__main__':raise SystemExit(main())
