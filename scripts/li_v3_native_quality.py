"""Offline native LI truncation and temporal-support diagnostic, no promotion."""
import argparse
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from datetime import datetime

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import geo_obs_li_archive as archive
import geo_obs_li_sequence as seq
import h5py
import numpy as np
from pyproj import Geod

RADII=(5,10,20,50)
WARNINGS=('l1b_missing_warning','l1b_geolocation_warning','l1b_radiometric_warning')


def index_hypotheses(indices,duration):
    """Report both index conventions; do not infer a provider contract from a sample."""
    archive.require(indices.ndim==1 and indices.dtype.kind=='u' and
                    duration.ndim==1 and duration.dtype.kind=='u','invalid truncation fields')
    idx=indices.astype(np.int64)
    archive.require(len(np.unique(idx))==len(idx),'duplicate truncated index')
    result={}
    for base in (0,1):
        pos=idx-base
        valid=bool(((pos>=0)&(pos<len(duration))).all())
        selected=duration[pos].astype(int).tolist() if valid else None
        result[str(base)]=dict(in_bounds=valid,count=len(idx),
            duration_min_ms=min(selected) if selected else None,
            duration_max_ms=max(selected) if selected else None,
            duration_ge_3000_ms=sum(x>=3000 for x in selected) if selected is not None else None)
    return result


def product_diagnostic(path,p):
    # Reuse unchanged decoder for full identity, ZIP/manifest, HDF5 and quality validation.
    checked,data=seq.audit_product(path,p)
    raw=archive.read_bounded(path,archive.MAX_NATIVE)
    archive.require(archive.sha(raw)==checked['sha256'],'native bytes changed')
    if 'sha256' in p:
        archive.require(checked['sha256']==p['sha256'],'original native hash mismatch')
    start=(datetime.fromisoformat(p['start'])-seq.EPOCH).total_seconds()
    end=(datetime.fromisoformat(p['end'])-seq.EPOCH).total_seconds()
    t=data['flash_time']; mask=(t>=start)&(t<end)
    _,_,dist=Geod(ellps='WGS84').inv(np.full(len(t),seq.SITE[0]),
        np.full(len(t),seq.SITE[1]),data['longitude'],data['latitude']) if len(t) else (None,None,np.empty(0))
    trunc=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in sorted(n for n in z.namelist() if 'CHK-BODY' in n and n.endswith('.nc')):
            with h5py.File(io.BytesIO(z.read(name)),'r') as h:
                seq.identity(h,p)
                duration=seq.member(h,'flash_duration')
                indices=seq.member(h,'truncated_flashes')
                archive.require(duration.size<=seq.MAX_ROWS and indices.size<=seq.MAX_ROWS,'row cap')
                trunc.append(index_hypotheses(indices[:],duration[:]))
    archive.require(sum(c['0']['count'] for c in trunc)==sum(q['truncated'] for q in checked['quality']),
                    'truncation count disagreement')
    return dict(product=p['product'],sha256=checked['sha256'],start=p['start'],end=p['end'],
        rows=len(t),strict_rows=int(mask.sum()),before_cycle=int((t<start).sum()),
        after_cycle=int((t>=end).sum()),truncated_indices=sum(c['0']['count'] for c in trunc),
        chunk_index_hypotheses=trunc,
        quality_all_flags_clear=all(all(q['warnings'].get(w)==0 for w in WARNINGS) and
            bool(q['aux_status']) and all(a==0 for a in q['aux_status']) for q in checked['quality']),
        recorded_centres_in_native_cycle={str(r):int((mask&(dist<=r*1000)).sum()) for r in RADII},
        local_pixel_coverage_verified=False,physical_flash_density=None,
        physical_flash_deduplication_verified=False)


def audit(snapshot,expected_sha):
    snapshot=archive.private_path(snapshot)
    archive.require(bool(archive.HEX.fullmatch(expected_sha)),'external SHA required')
    checked=archive.verify(snapshot)
    archive.require(checked['archive_sha256']==expected_sha,'external SHA mismatch')
    raw=archive.read_bounded(snapshot,archive.MAX_TOTAL)
    archive.require(archive.sha(raw)==expected_sha,'snapshot changed')
    rows=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as z, tempfile.TemporaryDirectory(prefix='li-quality-') as tmp:
        report=archive.strict_json(z.read('replay.json'))
        for p in report['products']:
            if p['state']!='NATIVE_DIAGNOSTIC_ONLY':
                rows.append(dict(product=p['product'],state=p['state']))
                continue
            path=Path(tmp)/(p['product']+'.zip')
            path.write_bytes(z.read('native/'+path.name))
            rows.append(dict(state='NATIVE_QUALITY_DIAGNOSTIC',**product_diagnostic(path,p)))
    valid=[r for r in rows if r['state']=='NATIVE_QUALITY_DIAGNOSTIC']
    result=dict(schema='li-native-quality-v3',state='DIAGNOSTIC_ONLY',
        snapshot_sha256=expected_sha,query_start=report['query_start'],query_end=report['query_end'],
        products=rows,decoded_products=len(valid),expected_products=len(rows),
        native_sequence_complete=report['sequence_native_complete'],
        flash_rows=sum(r['rows'] for r in valid),
        before_cycle_rows=sum(r['before_cycle'] for r in valid),
        after_cycle_rows=sum(r['after_cycle'] for r in valid),
        truncated_indices=sum(r['truncated_indices'] for r in valid),
        clear_quality_products=sum(r['quality_all_flags_clear'] for r in valid),
        truncation_index_base_certified=False,local_pixel_coverage_verified=False,
        physical_flash_deduplication_verified=False,physical_flash_density=None,
        lightning_jump=None,operational=False,ledger_eligible=False)
    result['receipt_sha256']=archive.sha(archive.canonical(result))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('--sha256',required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    result=audit(a.snapshot,a.sha256)
    with archive.private_path(a.out).open('x') as f:
        json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='products'},indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
