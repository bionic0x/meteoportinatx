"""Read-only final 24-hour scheduled recurrence audit.

Never promotes alerts or ledger eligibility. No acquisition and no remote writes.
Run IDs and expected immutable workflow head are explicit; private proof files
are discovered by exact run/attempt identity, never accepted on name alone.
"""
import argparse
import logging
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, build_opener

import li_cloud_actions as actions
import li_cloud_actions_verify as verifier
import li_cloud_queue as queue
import li_cloud_store as cloud
import li_gap_recovery as gap
from archive_store import GDriveStore
from geo_obs_li_equivalence import audit as scientific_replay
from geo_obs_li_hourly import window
from li_cloud_drive_preflight import inspect_root

LIMIT=24
DEADLINE=timedelta(minutes=30)
MAX_RUNS=48


def require(ok,message):
    cloud.require(ok,message)


def read_json(url,token):
    require(url.startswith(f'https://api.github.com/repos/{actions.REPO}/actions/'),'GitHub API boundary')
    req=Request(url,headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+token})
    with build_opener(actions.NoRedirect()).open(req,timeout=30) as res:
        raw=res.read(1048577)
    require(len(raw)<=1048576,'metadata cap')
    return cloud.archive.strict_json(raw)


def final_metadata(run_id,token):
    require(re.fullmatch(r'[0-9]{1,20}',run_id),'run identity')
    base=f'https://api.github.com/repos/{actions.REPO}/actions/runs/{run_id}'
    r=read_json(base,token)
    require(str(r['id'])==run_id and r['repository']['full_name']==actions.REPO
            and r['head_branch']=='main' and r['path'].split('@',1)[0]==verifier.WORKFLOW
            and r['event']=='schedule' and r['run_attempt']==1
            and r['status']=='completed' and r['conclusion']=='success','unqualified workflow')
    require(re.fullmatch(r'[0-9a-f]{40}',r['head_sha']),'head digest')
    jobs=read_json(base+'/attempts/1/jobs?per_page=100',token)
    require(jobs['total_count']==len(jobs['jobs'])<=10,'job inventory')
    selected={}
    for j in jobs['jobs']:
        if j['name'] in ('guard','tick','verify'):
            require(j['name'] not in selected and j['conclusion']=='success'
                    and j['status']=='completed' and j['run_id']==r['id'],'job identity')
            selected[j['name']]=j
    require(set(selected)=={'guard','tick','verify'},'missing independent jobs')
    require(len({selected[k]['id'] for k in selected})==3,'job identity overlap')
    times=[verifier.utc(selected[k][v]) for k in ('guard','tick','verify')
           for v in ('started_at','completed_at')]
    created=verifier.utc(r['created_at']);updated=verifier.utc(r['updated_at'])
    require(created<=times[0] and times==sorted(times) and times[-1]<=updated,'job chronology')
    return dict(id=r['id'],run_attempt=1,event=r['event'],head_branch=r['head_branch'],
                head_sha=r['head_sha'],created_at=r['created_at'],status=r['status'],
                conclusion=r['conclusion'],updated_at=r['updated_at'],
                tick_started_at=selected['tick']['started_at'],
                tick_completed_at=selected['tick']['completed_at'],
                verify_started_at=selected['verify']['started_at'],
                verify_completed_at=selected['verify']['completed_at'])


def unique_proof(store,folder,run_id):
    prefix=f'{run_id}-1-'
    names=store.list(folder)
    require(len(names)<=20000,'inventory cap')
    candidates=[n for n in names if n.startswith(prefix)]
    require(len(candidates)==1,'missing or ambiguous receipt')
    name=candidates[0]
    require(re.fullmatch(re.escape(prefix)+r'[0-9a-f]{64}\.json',name),'receipt name')
    digest=name[len(prefix):-5]
    return digest,cloud.archive.strict_json(cloud.readback(
        store,f'{folder}/{name}',digest,cloud.archive.MAX_META))


def anchored_history(store,backend):
    journal=actions.Journal(backend)
    anchor=tuple(journal.state['anchor'])
    require(journal.state['checkpoint'] is None and journal.state['hour'] is None
            and queue.head(store)==anchor and 0<anchor[0]<=1000,'settled bounded anchor required')
    history={}
    generation,digest=anchor
    while generation:
        raw=cloud.readback(store,queue.marker_path(generation),digest,cloud.archive.MAX_META)
        marker=cloud.archive.strict_json(raw)
        require(marker['schema']=='li-cloud-checkpoint-v1' and marker['generation']==generation
                and marker['operational'] is False,'checkpoint chain identity')
        history[generation]=digest
        digest=marker['parent_sha256'];generation-=1
        if generation:actions.check_digest(digest)
    require(digest is None,'invalid genesis parent')
    return history


def qualify(store,root,run_id,meta,head,history,replay=scientific_replay):
    require(str(meta['id'])==run_id and meta['event']=='schedule' and meta['run_attempt']==1
            and meta['head_branch']=='main' and meta['head_sha']==head
            and meta['status']=='completed' and meta['conclusion']=='success','scheduler identity')
    tick_hash,tick=unique_proof(store,f'{cloud.PREFIX}/ticks',run_id)
    _,proof=unique_proof(store,f'{cloud.PREFIX}/tick-verifications',run_id)
    require(tick['schema']=='li-actions-tick-v2' and tick['state']=='CYCLE_COMPLETE'
            and tick['run_id']==run_id and tick['run_attempt']=='1'
            and tick['commit_sha']==head and tick['event']=='schedule','tick identity')
    actions.check_anchor(tick['anchor'])
    require(history.get(tick['anchor'][0])==tick['anchor'][1] and tick['anchor'][0]>0,
            'tick checkpoint not independently anchored')
    require(proof['schema']=='li-actions-independent-tick-v1'
            and proof['tick_sha256']==tick_hash,'independent receipt identity')
    for doc in (tick,proof):
        require(all(doc[k] is False for k in ('operational','ledger_eligible',
                    'recurring_restore_verified')),'unexpected promotion')
    stable=('id','run_attempt','event','head_branch','head_sha','created_at')
    require(all(proof['scheduler'][k]==meta[k] for k in stable),'scheduler receipt mismatch')
    created=verifier.utc(meta['created_at']);hour,_=window(created)
    start=hour.isoformat();stop=hour+gap.HOUR
    begun=verifier.utc(tick['started_utc']);finished=verifier.utc(tick['finished_utc'])
    checked_at=verifier.utc(proof['verified_utc'])
    require(stop<=created<=verifier.utc(meta['tick_started_at'])<=begun<=finished
            <=verifier.utc(meta['tick_completed_at'])<=verifier.utc(meta['verify_started_at'])
            <=checked_at<=verifier.utc(meta['verify_completed_at'])<=verifier.utc(meta['updated_at']),
            'receipt chronology')
    require(len(tick['acquired'])<=2 and len(proof['captures'])==len(tick['acquired']),
            'capture inventory')
    latest=[x for x in tick['acquired'] if x['role']=='LATEST']
    matching=[x for x in proof['captures'] if x['role']=='LATEST']
    require(len(latest)==len(matching)==1,'new latest capture absent or ambiguous')
    a=latest[0];b=matching[0]
    require(a['start']==b['start']==start and b['scheduled_candidate'] is True
            and all(a[k]==b[k] for k in ('receipt_sha256','marker_sha256')),'wrong hour')
    for k in ('receipt_sha256','marker_sha256','snapshot_sha256'):
        actions.check_digest(b[k])
    data={r[0]:r for r in queue.load(store,tuple(tick['anchor']))}
    require(start in data and data[start][3:]==[b['receipt_sha256'],b['marker_sha256']],
            'historical checkpoint proof mismatch')
    with tempfile.TemporaryDirectory(prefix='recurrence-hour-',dir=root) as tmp:
        dest=Path(tmp)
        restored=cloud.restore(store,start,b['receipt_sha256'],dest,b['marker_sha256'])
        folder=dest/restored['capture']
        source=gap.signed_receipt(cloud.archive.read_bounded(folder/'hourly-receipt.json',
                                  cloud.archive.MAX_META),cloud.archive)
        require(source['mode']=='LIVE_EXPLICIT' and source['acquisition_attempted'] is True
                and source['acquisition_exit_code']==0 and source['query_start']==start
                and gap.utc_hour(source['query_end'])==stop,'not a new live capture')
        require(source['started_utc']==b['started_utc'] and source['finished_utc']==b['finished_utc']
                and begun<=verifier.utc(source['started_utc'])<=verifier.utc(source['finished_utc'])
                <=finished,'source execution timing')
        snap=restored['snapshot_sha256']
        require(snap==b['snapshot_sha256'],'snapshot identity')
        again=replay(folder/'snapshot.zip',snap)
        for rep in (b['replay'],again):
            require(rep['state']=='STRICT_REPLAY_MATCH' and rep['archive_sha256']==snap
                    and rep['decoded_cycles']==source['decoded_cycles']
                    and rep['sequence_native_complete'] is True and rep['strict_match'] is True
                    and rep['original_replay_sha256']==rep['independent_replay_sha256']
                    and rep['max_absolute_difference_m']==0,'strict scientific replay')
        require(b['replay']['original_replay_sha256']==again['original_replay_sha256'],
                'replay identity changed')
    return start, 'ON_TIME' if verifier.utc(meta['verify_completed_at'])<=stop+DEADLINE else 'LATE'


def evaluate(store,root,ids,start,end,head,now,metadata,history,qualifier=qualify):
    require(end-start==timedelta(hours=LIMIT) and now>=end+DEADLINE,'24-hour mature interval required')
    require(isinstance(start,datetime) and isinstance(end,datetime),'datetime bounds required')
    require(gap.utc_hour(start.isoformat())==start and gap.utc_hour(end.isoformat())==end,
            'UTC hour bounds')
    require(re.fullmatch(r'[0-9a-f]{40}',head) and 1<=len(ids)<=MAX_RUNS
            and len(set(ids))==len(ids),'explicit head and unique run ids')
    windows={(start+i*gap.HOUR).isoformat():[] for i in range(LIMIT)}
    rejected=0
    for run_id in ids:
        try:
            require(re.fullmatch(r'[0-9]{1,20}',run_id),'run id')
            meta=metadata(run_id)
            key,state=qualifier(store,root,run_id,meta,head,history)
            require(key in windows and state in ('ON_TIME','LATE'),'outside audit interval')
            windows[key].append(state)
        except Exception:
            rejected+=1
    states={k:('MISSING' if not v else v[0] if len(v)==1 else 'AMBIGUOUS') for k,v in windows.items()}
    counts=Counter(states.values())
    passed=counts['ON_TIME']==LIMIT and rejected==0
    return dict(schema='li-actions-recurrence-audit-v1',expected_hours=LIMIT,counts=dict(counts),
                qualified_hours=counts['ON_TIME']+counts['LATE'],on_time_hours=counts['ON_TIME'],
                rejected_runs=rejected,deadline_minutes=30,windows=states,
                input_acceptance_pass=passed,recurring_restore_verified=passed,
                operational=False,ledger_eligible=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--read',action='store_true')
    p.add_argument('--start-utc',type=gap.utc_hour)
    p.add_argument('--end-utc',type=gap.utc_hour)
    p.add_argument('--head-sha')
    p.add_argument('--run-id',action='append')
    a=p.parse_args()
    if not a.read:
        print('PREVIEW_ONLY');return 0
    os.umask(0o077);logging.disable(logging.CRITICAL)
    try:
        require(a.start_utc is not None and a.end_utc is not None and a.run_id and a.head_sha,
                'explicit bounds, head and runs required')
        with tempfile.TemporaryDirectory(prefix='li-recurrence-') as tmp:
            base=Path(tmp);root=base/'work';root.mkdir(mode=0o700)
            sessions=base/'sessions';sessions.mkdir(mode=0o700)
            store=GDriveStore(state_dir=sessions)
            inspect_root(store,os.environ.get('LI_EXPECTED_DRIVE_ROOT_ID'))
            token=os.environ['GH_TOKEN']
            backend=actions.GitAnchor(token)
            history=anchored_history(store,backend)
            result=evaluate(store,root,a.run_id,a.start_utc,a.end_utc,a.head_sha,
                            datetime.now(timezone.utc),lambda rid:final_metadata(rid,token),history)
            require(anchored_history(store,backend)==history,'journal advanced during audit')
        # Print counts only; no private proof or native data.
        print('RECURRENCE_AUDIT',result['qualified_hours'],result['on_time_hours'],result['rejected_runs'])
        return 0 if result['recurring_restore_verified'] else 2
    except Exception as exc:
        print('RECURRENCE_AUDIT_BLOCKED '+type(exc).__name__);return 2

if __name__=='__main__':raise SystemExit(main())
