"""Research-only independent FCI HDF5 decoder for standard-compressed archived strips.

Never replaces Satpy for unsupported encodings. No provider, network or credentials.
"""
import hashlib
from pathlib import Path
import numpy as np

MAX_STRIP_PIXELS=2_000_000
MAX_BYTES=128*1024**2
CHANNELS=('ir_105','wv_63')


def require(ok,why):
    if not ok:
        raise ValueError(why)


def scalar(v):
    a=np.asarray(v)
    require(a.size==1,'scalar metadata')
    return a.item()


def calibrate(raw,scale,offset,valid_range,fill,coefficients):
    raw=np.asarray(raw)
    require(raw.dtype.kind in 'iu' and raw.ndim==2 and 0<raw.size<=MAX_STRIP_PIXELS,
            'bounded packed radiance')
    lo,hi=valid_range
    vc,a,b,c1,c2=map(np.float32,coefficients)
    scale,offset=np.float32(scale),np.float32(offset)
    require(np.isfinite([vc,a,b,c1,c2,scale,offset]).all() and
            min(vc,a,c1,c2,scale)>0 and 0<=lo<=hi<=4095 and not lo<=fill<=hi,
            'unsupported cold radiance packing')
    rad=raw.astype(np.float32)*scale+offset
    valid=(raw>=lo)&(raw<=hi)&(raw!=fill)&(rad>0)
    rad=np.where(valid,rad,np.float32(np.nan))
    return c2*vc/(a*np.log(1+c1*vc**np.float32(3)/rad))-b/a


def read_channel(group):
    d=group['effective_radiance']
    require(d.ndim==2 and 0<d.size<=MAX_STRIP_PIXELS,'bounded native strip')
    filters=d.id.get_create_plist()
    require(all(filters.get_filter(i)[0] in (1,2,3) for i in range(filters.get_nfilters())),
            'unsupported HDF5 filter: use reviewed Satpy reader')
    require(scalar(d.attrs['units']) in ('mW.m-2.sr-1.(cm-1)-1',b'mW.m-2.sr-1.(cm-1)-1'),
            'radiance units')
    keys=('coefficient_wavenumber','coefficient_a','coefficient_b','constant_c1','constant_c2')
    coeff=[]
    for key in keys:
        v=group['radiance_to_bt_conversion_'+key]
        n=scalar(v[()])
        require('_FillValue' not in v.attrs or n!=scalar(v.attrs['_FillValue']),'missing coefficient')
        coeff.append(n)
    ir=calibrate(d[:],scalar(d.attrs['scale_factor']),scalar(d.attrs['add_offset']),
                 d.attrs['valid_range'],scalar(d.attrs['_FillValue']),coeff)
    q=group['pixel_quality']
    require(q.shape==ir.shape and q.dtype.kind=='u' and q.dtype.itemsize==1,'native quality layout')
    return ir,q[:]


def verified_strip(path,expected_sha256):
    import h5py
    path=Path(path)
    require(path.is_file() and 0<path.stat().st_size<=MAX_BYTES,'bounded original')
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):
            digest.update(block)
    require(digest.hexdigest()==expected_sha256,'original SHA256 mismatch')
    with h5py.File(path,'r') as f:
        result={}
        for channel in CHANNELS:
            g=f['data/'+channel+'/measured']
            x,y=g['x'][:],g['y'][:]
            require(x.ndim==y.ndim==1 and x.dtype.kind in 'iu' and y.dtype.kind in 'iu' and
                    2<=len(x)<=5568 and 2<=len(y)<=5568 and
                    np.all(np.diff(x.astype(np.int64))==1) and np.all(np.diff(y.astype(np.int64))==1),
                    'native index axes')
            bt,q=read_channel(g)
            require(bt.shape==(len(y),len(x)),'native dimensions')
            result[channel]=dict(x=x,y=y,bt_k=bt,raw_quality=q)
        require(all(np.array_equal(result[CHANNELS[0]][k],result[CHANNELS[1]][k]) for k in ('x','y')),
                'channel index mismatch')
    return result
