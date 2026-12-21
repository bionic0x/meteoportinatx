"""Offline AF/AFA sparse-array structural diagnostic, never a coverage mask."""
import argparse
import hashlib
import io
import json
import re
from pathlib import Path

import h5py
import numpy as np

MAX_BYTES=128*1024**2
MAX_ROWS=6_000_000
MAX_WINDOWS=1440
GRID=5568
FIELDS={'AF':'flash_accumulation','AFA':'accumulated_flash_area'}
WARNINGS=('l1b_missing_warning','l1b_geolocation_warning','l1b_radiometric_warning')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sparse_windows(starts,offsets,x,y,values,warnings):
    """Zero-based offset interpretation is a candidate until native parity."""
    starts,offsets,x,y,values=map(np.asarray,(starts,offsets,x,y,values))
    n=len(starts)
    require(starts.ndim==1 and starts.dtype.kind in 'iuf' and 0<n<=MAX_WINDOWS
            and np.isfinite(starts).all() and (np.diff(starts)>0).all(),'invalid start times')
    require(offsets.ndim==1 and offsets.dtype.kind in 'iu' and len(offsets)==n,
            'invalid offsets')
    require(x.ndim==y.ndim==values.ndim==1 and len(x)==len(y)==len(values)<=MAX_ROWS,
            'sparse array alignment')
    require(x.dtype.kind in 'iu' and y.dtype.kind in 'iu' and values.dtype.kind in 'iu',
            'integer sparse fields required')
    off=offsets.astype(np.int64)
    require(off[0]==0 and (off>=0).all() and (off<=len(x)).all() and
            (np.diff(off)>=0).all(),'unsupported offset convention')
    require(((x>=1)&(x<=GRID)&(y>=1)&(y<=GRID)).all(),'grid bounds')
    require((values>=0).all(),'negative accumulation')
    require(set(warnings)==set(WARNINGS),'warning inventory')
    warning_arrays={k:np.asarray(v) for k,v in warnings.items()}
    require(all(v.shape==(n,) and v.dtype.kind in 'iub' and
                np.isin(v,[0,1,2]).all() for v in warning_arrays.values()),'warning shape/value')
    out=[]
    for i,(lo,hi) in enumerate(zip(off,np.r_[off[1:],len(x)])):
        pairs=(x[lo:hi].astype(np.int64)-1)*GRID+y[lo:hi].astype(np.int64)-1
        require(len(np.unique(pairs))==len(pairs),'duplicate sparse grid pixel')
        v=values[lo:hi]
        flags={k:int(a[i]) for k,a in warning_arrays.items()}
        out.append(dict(start_seconds_since_2000=float(starts[i]),
            state='SPARSE_RECORDS_PRESENT' if len(v) else 'EMPTY_SPARSE_RECORDS',
            contributing_pixels=int(len(v)),positive_pixels=int((v>0).sum()),
            maximum_raw_value=int(v.max()) if len(v) else None,
            warnings=flags,reported_warnings_clear=all(a==0 for a in flags.values()),
            local_exposure_verified=False,physical_flash_count=None))
    return out


def text_attr(obj,key):
    val=obj.attrs[key]
    return val.decode('ascii') if isinstance(val,bytes) else str(val)


def dataset(h,name,cap):
    require(isinstance(h.get(name,getlink=True),h5py.HardLink),'nonlocal dataset link')
    d=h[name]
    require(isinstance(d,h5py.Dataset) and not d.is_virtual and not d.external and
            d.ndim==1 and d.size<=cap and d.dtype.kind in 'iufb','dataset shape/storage')
    a=d[:]
    require(np.isfinite(a).all(),'nonfinite dataset')
    for key in ('_FillValue','missing_value'):
        require(all((a!=v).all() for v in np.asarray(d.attrs.get(key,[])).ravel()),'fill value in sparse rows')
    return a


def audit(path,expected_sha,kind):
    require(kind in FIELDS and bool(re.fullmatch('[a-f0-9]{64}',expected_sha)),'type/hash')
    path=Path(path)
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=MAX_BYTES,'native size')
    with path.open('rb') as f:
        raw=f.read(MAX_BYTES+1)
    require(len(raw)<=MAX_BYTES and hashlib.sha256(raw).hexdigest()==expected_sha,'external SHA mismatch')
    with h5py.File(io.BytesIO(raw),'r') as h:
        require(text_attr(h,'type')==kind and text_attr(h,'source')=='LI','native identity')
        t=h['accumulation_start_times']
        require(text_attr(t,'units')=='seconds since 2000-01-01 00:00:00.0','time units')
        times=dataset(h,'accumulation_start_times',MAX_WINDOWS)
        offsets=dataset(h,'accumulation_offsets',MAX_WINDOWS)
        x,y=(dataset(h,k,MAX_ROWS) for k in ('x','y'))
        values=dataset(h,FIELDS[kind],MAX_ROWS)
        warnings={k:dataset(h,k,MAX_WINDOWS) for k in WARNINGS}
        rows=sparse_windows(times,offsets,x,y,values,warnings)
    report=dict(schema='li-sparse-accumulation-diagnostic-v1',state='DIAGNOSTIC_ONLY',
        native_sha256=expected_sha,kind=kind,grid_size=GRID,windows=rows,
        window_count=len(rows),sparse_rows=len(values),offset_base_candidate=0,
        native_offset_semantics_certified=False,local_pixel_coverage_verified=False,
        physical_flash_density=None,lightning_jump=None,operational=False,ledger_eligible=False)
    report['receipt_sha256']=hashlib.sha256(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('native_nc',type=Path);p.add_argument('--sha256',required=True)
    p.add_argument('--kind',choices=FIELDS,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    require(not (root/'.git').exists() or all(root!=x.resolve() and root not in x.resolve().parents
        for x in (a.native_nc,a.out)),'private inputs/outputs outside repository')
    r=audit(a.native_nc,a.sha256,a.kind)
    with a.out.open('x') as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='windows'},indent=2))


if __name__=='__main__':main()
