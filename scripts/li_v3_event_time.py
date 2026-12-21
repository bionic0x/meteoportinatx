"""Reconstruct raw LI nominal-time record bins from verified private snapshots.
Native transport support is NOT local exposure or physical flash completeness.
"""
import argparse
import io
import json
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import geo_obs_li_archive as archive
import geo_obs_li_sequence as seq
import numpy as np
from pyproj import Geod

MAX_SNAPSHOTS=26
MAX_ROWS=6_000_000
RADII=(5,10,20,50)


def utc(value):
    t=datetime.fromisoformat(value.replace('Z','+00:00'))
    archive.require(t.utcoffset()==timedelta(0) and not t.microsecond,'UTC whole seconds required')
    return t


def seconds(t):
    return (t-seq.EPOCH).total_seconds()


def bins(start,end,step):
    archive.require(step in (60,120,300,600) and start<end and
                    (end-start).total_seconds()<=86400 and
                    seconds(start)%step==0 and seconds(end)%step==0,'aligned 1–24h or shorter interval required')
    return [(start+timedelta(seconds=i),start+timedelta(seconds=i+step))
            for i in range(0,int((end-start).total_seconds()),step)]


def union_seconds(intervals,lo,hi):
    merged=[]
    for a,b in sorted((max(a,lo),min(b,hi)) for a,b in intervals if a<hi and b>lo):
        if merged and a<=merged[-1][1]:
            merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    return sum(b-a for a,b in merged)


def accumulate(products,start,end,step):
    windows=bins(start,end,step)
    origin=seconds(start); stop=seconds(end)
    n=len(windows); counts=np.zeros(n,dtype=np.int64)
    strict_counts=np.zeros(n,dtype=np.int64)
    radius_counts={r:np.zeros(n,dtype=np.int64) for r in RADII}
    support=[]; clean=[]; ids=[]; total=0; early=0; late=0
    seen={}
    for p,data in products:
        name=p['product']; sha=p['sha256']
        archive.require(archive.HEX.fullmatch(sha),'native digest required')
        if name in seen:
            archive.require(seen[name]==sha,'conflicting native identity')
            continue
        seen[name]=sha
        a,b=seconds(utc(p['start'])),seconds(utc(p['end']))
        archive.require(b-a==600,'native cycle duration')
        t=np.asarray(data['flash_time'])
        f=np.asarray(data['flash_id'])
        lat=np.asarray(data['latitude']);lon=np.asarray(data['longitude'])
        archive.require(t.ndim==1 and f.shape==lat.shape==lon.shape==t.shape and
                        f.dtype.kind=='u' and np.isfinite(t).all() and
                        np.isfinite(lat).all() and np.isfinite(lon).all() and
                        (abs(lat)<=90).all() and (abs(lon)<=180).all(),'invalid native rows')
        total+=len(t)
        archive.require(total<=MAX_ROWS,'diagnostic row cap')
        ids.append(f.astype(np.uint64))
        early+=int((t<a).sum());late+=int((t>=b).sum())
        support.append((a,b))
        if p['quality_clear'] is True:
            clean.append((a,b))
        take=(t>=origin)&(t<stop)
        i=np.floor((t[take]-origin)/step).astype(np.int64)
        counts+=np.bincount(i,minlength=n)
        strict=(t[take]>=a)&(t[take]<b)
        strict_counts+=np.bincount(i[strict],minlength=n)
        if i.size:
            _,_,dist=Geod(ellps='WGS84').inv(np.full(i.size,seq.SITE[0]),
                np.full(i.size,seq.SITE[1]),lon[take],lat[take])
            for r in RADII:
                radius_counts[r]+=np.bincount(i[dist<=r*1000],minlength=n)
    repeated=total-len(np.unique(np.concatenate(ids))) if ids else 0
    rows=[]
    for i,(a,b) in enumerate(windows):
        observed=union_seconds(support,seconds(a),seconds(b))
        quality=union_seconds(clean,seconds(a),seconds(b))
        state=('NATIVE_SUPPORT_FULL' if observed==step and quality==step else
               'NATIVE_SUPPORT_QUALITY_FLAGGED' if observed==step else
               'NATIVE_SUPPORT_PARTIAL' if observed else 'NATIVE_SUPPORT_UNKNOWN')
        # Counts are raw received records, even if a late-delivered row falls in a gap.
        # Null for a fully unsupported bin with no observed records, never infer zero.
        has_evidence=bool(observed or counts[i])
        rows.append(dict(start=a.isoformat(),end=b.isoformat(),state=state,
            native_support_seconds=observed,clear_reported_quality_seconds=quality,
            raw_received_rows=int(counts[i]) if has_evidence else None,
            rows_inside_own_cycle=int(strict_counts[i]) if has_evidence else None,
            raw_received_centres_by_radius_km={str(r):int(radius_counts[r][i]) for r in RADII} if has_evidence else None,
            local_exposure_verified=False,physical_flash_density=None,lightning_jump=None))
    return dict(schema='li-event-time-diagnostic-v1',state='DIAGNOSTIC_ONLY',
        query_start=start.isoformat(),query_end=end.isoformat(),bin_seconds=step,
        unique_native_products=len(seen),decoded_rows=total,raw_id_repeat_occurrences=repeated,
        before_own_cycle_rows=early,after_own_cycle_rows=late,
        full_clear_native_bins=sum(r['state']=='NATIVE_SUPPORT_FULL' for r in rows),
        total_bins=n,bins=rows,delivery_tail_complete_verified=False,
        local_pixel_coverage_verified=False,physical_flash_deduplication_verified=False,
        physical_flash_density=None,lightning_jump=None,operational=False,ledger_eligible=False)


def native_products(snapshots):
    seen={}
    for path,sha in snapshots:
        path=archive.private_path(path)
        checked=archive.verify(path)
        archive.require(checked['archive_sha256']==sha,'external snapshot hash mismatch')
        raw=archive.read_bounded(path,archive.MAX_TOTAL)
        archive.require(archive.sha(raw)==sha,'snapshot changed')
        with zipfile.ZipFile(io.BytesIO(raw)) as z,tempfile.TemporaryDirectory(prefix='li-event-time-') as tmp:
            replay=archive.strict_json(z.read('replay.json'))
            for p in replay['products']:
                if p['state']!='NATIVE_DIAGNOSTIC_ONLY':
                    continue
                name=p['product']
                if name in seen:
                    archive.require(seen[name]==p['sha256'],'conflicting native identity')
                    continue
                target=Path(tmp)/(name+'.zip')
                target.write_bytes(z.read('native/'+target.name))
                checked,data=seq.audit_product(target,p)
                archive.require(checked['sha256']==p['sha256'],'native hash disagreement')
                seen[name]=p['sha256']
                quality=all(all(v==0 for v in q['warnings'].values()) and
                            bool(q['aux_status']) and all(a==0 for a in q['aux_status'])
                            for q in checked['quality'])
                yield dict(p,quality_clear=quality),data


def audit(snapshots,start,end,step):
    archive.require(0<len(snapshots)<=MAX_SNAPSHOTS,'snapshot count cap')
    archive.require(all(archive.HEX.fullmatch(sha) for _,sha in snapshots),'external SHA required')
    result=accumulate(native_products(snapshots),start,end,step)
    result['input_snapshot_sha256']=[sha for _,sha in snapshots]
    result['receipt_sha256']=archive.sha(archive.canonical(result))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--snapshot',nargs=2,action='append',required=True,metavar=('PATH','SHA256'))
    p.add_argument('--start-utc',type=utc,required=True)
    p.add_argument('--end-utc',type=utc,required=True)
    p.add_argument('--bin-seconds',type=int,default=120)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    result=audit(a.snapshot,a.start_utc,a.end_utc,a.bin_seconds)
    with archive.private_path(a.out).open('x') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='bins'},indent=2))


if __name__=='__main__':main()
