"""Research-only two-sigma lightning-jump kernel with strict exposure admission.

No detector is enabled by raw LFL centre counts or a complete native archive.
The future cell-bin contract carries caller assertions, not provider proof.
"""
import argparse
import hashlib
import json
import re
import statistics
from datetime import datetime, timedelta
from pathlib import Path

STEP=timedelta(seconds=120)
HISTORY=7
MIN_RATE=10.0
SIGMA=2.0
MAX_BINS=720
HEX=re.compile(r'[0-9a-f]{64}')
REQUIRED_FLAGS=('local_exposure_verified','physical_flash_deduplication_verified',
                'delivery_tail_complete_verified','cell_assignment_verified')
SCHEMA='li-cell-flash-bins-v1'


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def utc(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    if t.utcoffset()!=timedelta(0) or t.microsecond:
        raise ValueError('UTC whole-second timestamps required')
    return t


def unknown(reason):
    return dict(state=reason,lightning_jump=None,rate_per_minute=None,
                change_per_minute_squared=None,sigma_level=None,
                history_sd=None,operational=False)


def score_window(rows):
    """Pure reference kernel; caller-supplied evidence is not authenticated here."""
    if len(rows)<HISTORY:
        return unknown('UNKNOWN_SPINUP')
    if len(rows)!=HISTORY:
        raise ValueError('exactly seven bins required')
    try:
        times=[(utc(r['start']),utc(r['end'])) for r in rows]
    except (ValueError,TypeError,KeyError,AttributeError):
        return unknown('UNKNOWN_TIME_SUPPORT')
    if (any(b-a!=STEP or a.second or a.minute%2 for a,b in times) or
            any(a[1]!=b[0] for a,b in zip(times,times[1:]))):
        return unknown('UNKNOWN_TIME_SUPPORT')
    cell=rows[0].get('cell_id')
    if not isinstance(cell,str) or not cell or any(r.get('cell_id')!=cell for r in rows):
        return unknown('UNKNOWN_CELL_TRACK')
    if any(any(r.get(f) is not True for f in REQUIRED_FLAGS) or
           type(r.get('native_support_seconds')) is not int or r['native_support_seconds']!=120 or
           type(r.get('clear_reported_quality_seconds')) is not int or r['clear_reported_quality_seconds']!=120 or
           not isinstance(r.get('evidence_sha256'),str) or not HEX.fullmatch(r['evidence_sha256'])
           for r in rows):
        return unknown('UNKNOWN_EXPOSURE_OR_QUALITY')
    counts=[r.get('physical_flash_count') for r in rows]
    if any(type(n) is not int or not 0<=n<=2_000_000 for n in counts):
        return unknown('UNKNOWN_FLASH_COUNT')
    rates=[n/2 for n in counts]
    changes=[(b-a)/2 for a,b in zip(rates,rates[1:])]
    current=changes[-1]
    sd=statistics.stdev(changes[:-1])
    result=dict(rate_per_minute=rates[-1],change_per_minute_squared=current,
                history_sd=sd,sigma_level=current/sd if sd>0 else None,
                lightning_jump=None,operational=False)
    if rates[-1]<=MIN_RATE:
        return dict(result,state='BELOW_ACTIVATION_RATE',lightning_jump=False)
    if sd==0:
        return dict(result,state='UNKNOWN_ZERO_BASELINE_VARIANCE')
    hit=current>SIGMA*sd
    return dict(result,state='JUMP_CANDIDATE' if hit else 'NO_JUMP_CANDIDATE',
                lightning_jump=hit)


def evaluate(report):
    """Evaluate only the explicit future physical-cell contract, never raw LFL."""
    if not isinstance(report,dict):
        raise ValueError('JSON object required')
    original=dict(report)
    given=original.pop('receipt_sha256',None)
    if not isinstance(given,str) or not HEX.fullmatch(given) or digest(original)!=given:
        raise ValueError('input receipt hash mismatch')
    base=dict(schema='li-lightning-jump-reference-v1',input_receipt_sha256=given,
              method='2sigma_research_kernel',bin_seconds=120,history_minutes=14,
              minimum_rate_per_minute=MIN_RATE,sigma_threshold=SIGMA,
              baseline_ddof=1,source_evidence_authenticated=False,
              operational=False,ledger_eligible=False)
    if report.get('schema')!=SCHEMA:
        result=dict(base,state='UNKNOWN_UNQUALIFIED_SOURCE',lightning_jump=None,bins=[])
    else:
        rows=report.get('bins')
        if not isinstance(rows,list) or len(rows)>MAX_BINS or any(not isinstance(r,dict) for r in rows):
            raise ValueError('invalid series or bin cap')
        out=[]
        for i,row in enumerate(rows):
            item=score_window(rows[max(0,i-HISTORY+1):i+1])
            out.append(dict(start=row.get('start'),end=row.get('end'),**item))
        result=dict(base,state='RESEARCH_ONLY',bins=out,lightning_jump=None,
                    candidate_bins=sum(r['state']=='JUMP_CANDIDATE' for r in out))
    result['receipt_sha256']=digest(result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    for path in (a.input,a.out):
        resolved=path.resolve()
        if (root/'.git').exists() and (resolved==root or root in resolved.parents):
            p.error('private reports outside checkout')
    if a.input.is_symlink() or not a.input.is_file() or a.input.stat().st_size>8*1024**2:
        p.error('bounded regular private report required')
    def strict_pairs(pairs):
        obj={}
        for k,v in pairs:
            if k in obj: raise ValueError('duplicate JSON key')
            obj[k]=v
        return obj
    with a.input.open('rb') as f:
        data=f.read(8*1024**2+1)
    if len(data)>8*1024**2: raise ValueError('report exceeds cap')
    report=json.loads(data,object_pairs_hook=strict_pairs)
    result=evaluate(report)
    with a.out.open('x') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='bins'},indent=2))
    return 0 if result['state']=='RESEARCH_ONLY' else 2


if __name__=='__main__':raise SystemExit(main())
