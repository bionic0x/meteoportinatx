"""Read-only inventory of workflow trust boundaries and fixed artifact inputs.

Static triage, not a proof of effective permissions or conditional reachability.
No secret values, full expressions, environment values or shell bodies exported.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

import yaml

PR_EVENTS={'pull_request','pull_request_target'}
OTHER_EVENTS={'workflow_run','issue_comment','repository_dispatch'}
SECRET=re.compile(r'\bsecrets\s*(?:\.|\[)',re.I)
# También cuando el número fijo es el valor por defecto de una entrada manual.
FIXED_RUN=re.compile(r'\brun-id\s*:\s*(?:\$\{\{[^}\n]*\|\|\s*)?[\x27\x22]?(\d{6,})')
FIXED_ASSET=re.compile(r'actions/artifacts/(\d{6,})/zip')


def string_values(obj):
    if isinstance(obj,dict):
        for v in obj.values():yield from string_values(v)
    elif isinstance(obj,list):
        for v in obj:yield from string_values(v)
    elif isinstance(obj,str):yield obj


def events(value):
    if isinstance(value,str):return {value}
    if isinstance(value,list):return set(value)
    if isinstance(value,dict):return set(value)
    raise ValueError('unsupported event declaration')


def permissions(value):
    if value is None:return 'INHERITED_UNKNOWN',[]
    if value=='write-all':return 'EXPLICIT_WRITE_ALL',['*']
    if value=='read-all':return 'EXPLICIT_READ',[]
    if not isinstance(value,dict):raise ValueError('unsupported permissions')
    writes=sorted(k for k,v in value.items() if v=='write')
    if any(v not in ('read','write','none') for v in value.values()):
        raise ValueError('unsupported permission value')
    return ('EXPLICIT_WRITE' if writes else 'EXPLICIT_NO_WRITE'),writes


def scan(path):
    raw=path.read_bytes()
    if not 0<len(raw)<=2*1024**2:raise ValueError('workflow byte bounds')
    source=raw.decode('utf-8')
    doc=yaml.load(source,Loader=yaml.BaseLoader)
    if not isinstance(doc,dict) or not isinstance(doc.get('jobs'),dict):
        raise ValueError('unsupported workflow schema')
    ev=events(doc.get('on'))
    global_secrets=any(SECRET.search(x) for x in string_values({k:v for k,v in doc.items() if k!='jobs'}))
    jobs=[]
    for name,job in doc['jobs'].items():
        if not isinstance(job,dict):raise ValueError('unsupported job')
        mode,writes=permissions(job.get('permissions',doc.get('permissions')))
        uses_secret=global_secrets or any(SECRET.search(x) for x in string_values(job))
        guard=str(job.get('if',''))
        marker='github.ref' in guard and 'refs/heads/main' in guard
        pr=bool(ev&PR_EVENTS)
        flags=[]
        if pr and (writes or uses_secret or mode=='INHERITED_UNKNOWN'):
            flags.append('PR_SENSITIVE_REVIEW')
        if uses_secret and 'workflow_dispatch' in ev and not marker:
            flags.append('DISPATCH_BRANCH_REVIEW')
        if ev&OTHER_EVENTS and (writes or uses_secret):
            flags.append('INDIRECT_TRIGGER_REVIEW')
        if 'uses' in job:flags.append('REUSABLE_WORKFLOW_REVIEW')
        jobs.append(dict(job=name,permissions=mode,write_scopes=writes,
                         secret_reference=bool(uses_secret),main_guard_marker=marker,flags=flags))
    return dict(file=path.name,sha256=hashlib.sha256(raw).hexdigest(),
                events=sorted(ev),jobs=jobs,fixed_run_ids=sorted(set(FIXED_RUN.findall(source))),
                direct_artifact_ids=sorted(set(FIXED_ASSET.findall(source))))


def inventory(root):
    folder=root/'.github'/'workflows'
    files=sorted(p for p in folder.iterdir() if p.suffix in ('.yml','.yaml') and p.is_file())
    if not 0<len(files)<=1000:raise ValueError('workflow count')
    rows=[];errors=[]
    for p in files:
        try:rows.append(scan(p))
        except (ValueError,TypeError,yaml.YAMLError,UnicodeError) as e:
            errors.append(dict(file=p.name,error_type=type(e).__name__))
    return dict(schema='workflow-security-inventory-v1',scope='STATIC_TRIAGE_ONLY',
                workflow_count=len(files),parsed_count=len(rows),errors=errors,
                sensitive_pr_jobs=sum('PR_SENSITIVE_REVIEW' in j['flags'] for r in rows for j in r['jobs']),
                dispatch_branch_review_jobs=sum('DISPATCH_BRANCH_REVIEW' in j['flags'] for r in rows for j in r['jobs']),
                fixed_run_ids=sorted({x for r in rows for x in r['fixed_run_ids']}),
                direct_artifact_ids=sorted({x for r in rows for x in r['direct_artifact_ids']}),
                effective_permissions_verified=False,branch_protection_verified=False,
                environment_policy_verified=False,all_security_issues_closed=False,workflows=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    r=inventory(a.root)
    with a.out.open('x') as f:json.dump(r,f,sort_keys=True,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='workflows'},sort_keys=True))
    return 2 if r['errors'] else 0


if __name__=='__main__':raise SystemExit(main())
