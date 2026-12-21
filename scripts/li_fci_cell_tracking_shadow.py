"""Research-only adjacent FCI cold-cloud object tracker on a verified common grid.

Caller supplies calibrated L1c IR 10.5 brightness temperature and quality masks;
optional L2 CTTH is a separate retrieval with its own validity. This kernel does
not authenticate those inputs, infer cloud height, or certify LI exposure.
"""
from datetime import datetime, timedelta

import numpy as np
from scipy import ndimage

CAP=500_000
MAX_OBJECTS=256
CONNECTIVITY=np.ones((3,3),dtype=bool)


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def utc(t):
    x=datetime.fromisoformat(t.replace('Z','+00:00'))
    require(x.utcoffset()==timedelta(0) and x.microsecond==0,'UTC whole seconds required')
    return x


def scene(s):
    t=utc(s['time_utc'])
    x,y=np.asarray(s['x_m']),np.asarray(s['y_m'])
    require(x.ndim==y.ndim==1 and 2<=len(x) and 2<=len(y) and len(x)*len(y)<=CAP,
            'bounded 2D grid required')
    for axis in (x,y):
        d=np.diff(axis)
        require(np.isfinite(axis).all() and (np.all(d>0) or np.all(d<0)) and
                np.allclose(d,d[0],rtol=0,atol=.001) and 100<=abs(d[0])<=10000,
                'regular projected grid required')
    shape=(len(y),len(x))
    bt=np.asarray(s['ir105_bt_k']);valid=np.asarray(s['bt_valid'])
    require(bt.shape==valid.shape==shape and valid.dtype==np.bool_ and bt.dtype.kind in 'fi'
            and np.isfinite(bt[valid]).all() and ((bt[valid]>=150)&(bt[valid]<=350)).all(),
            'invalid IR brightness temperature or quality mask')
    ctth=s.get('ctth')
    if ctth is not None:
        h,c,q=(np.asarray(ctth[k]) for k in ('height_m','temperature_k','valid'))
        require(h.shape==c.shape==q.shape==shape and q.dtype==np.bool_ and
                h.dtype.kind in 'fi' and c.dtype.kind in 'fi' and
                np.isfinite(h[q]).all() and np.isfinite(c[q]).all() and
                ((h[q]>=0)&(h[q]<=25000)).all() and ((c[q]>=150)&(c[q]<=350)).all(),
                'invalid separate CTTH retrieval')
        ctth=(h,c,q)
    return t,x,y,bt,valid,ctth


def objects(x,y,bt,valid,common,ctth,threshold,min_pixels):
    labels,n=ndimage.label((bt<=threshold)&valid&common,structure=CONNECTIVITY)
    require(n<=MAX_OBJECTS,'object cap exceeded')
    out=[]
    invalid=ndimage.binary_dilation(~common,structure=CONNECTIVITY)
    invalid[[0,-1],:]=True;invalid[:,[0,-1]]=True
    for i,slc in enumerate(ndimage.find_objects(labels),1):
        mask=labels[slc]==i
        count=int(mask.sum())
        if count<min_pixels:continue
        row,col=np.nonzero(mask)
        row=row+slc[0].start;col=col+slc[1].start
        q=float(np.quantile(bt[row,col],.10))
        o=dict(object_id=i,pixels=count,x_m=float(x[col].mean()),y_m=float(y[row].mean()),
               bt_p10_k=q,censored=bool(invalid[row,col].any()),
               ctth_valid_fraction=None,cth_median_m=None,ctt_p10_k=None)
        if ctth is not None:
            h,c,v=ctth
            good=v[row,col]
            o['ctth_valid_fraction']=float(good.mean())
            # Full support only. No replacement of missing retrievals by IR BT.
            if good.all():
                o['cth_median_m']=float(np.median(h[row,col]))
                o['ctt_p10_k']=float(np.quantile(c[row,col],.10))
        out.append(o)
    return out


def track(first,second,threshold_k=235.,min_pixels=4,max_projected_speed_m_s=100.):
    require(np.isfinite(threshold_k) and 180<=threshold_k<=270 and
            type(min_pixels) is int and 1<=min_pixels<=1000 and
            np.isfinite(max_projected_speed_m_s) and 0<max_projected_speed_m_s<=150,
            'invalid experimental configuration')
    t0,x0,y0,bt0,v0,c0=scene(first)
    t1,x1,y1,bt1,v1,c1=scene(second)
    dt=(t1-t0).total_seconds()
    require(300<=dt<=900,'adjacent five to fifteen minute scenes required')
    require(np.array_equal(x0,x1) and np.array_equal(y0,y1) and
            isinstance(first.get('grid_id'),str) and bool(first['grid_id']) and
            first['grid_id']==second.get('grid_id'),'exact common grid required')
    common=v0&v1
    base=dict(schema='fci-cold-object-shadow-v1',state='RESEARCH_ONLY',
              elapsed_seconds=dt,threshold_k=float(threshold_k),minimum_pixels=min_pixels,
              common_valid_fraction=float(common.mean()),grid_provenance_authenticated=False,
              native_scene_provenance_authenticated=False,physical_cell_identity_verified=False,
              local_exposure_verified=False,li_parallax_applied=False,
              lightning_jump=None,operational=False,ledger_eligible=False)
    if common.mean()<.95:
        return dict(base,state='UNKNOWN_COMMON_SUPPORT',tracks=[],first_objects=[],second_objects=[])
    a=objects(x0,y0,bt0,v0,common,c0,threshold_k,min_pixels)
    b=objects(x1,y1,bt1,v1,common,c1,threshold_k,min_pixels)
    forward={i:[] for i in range(len(a))}
    backward={i:[] for i in range(len(b))}
    for i,p in enumerate(a):
        for k,q in enumerate(b):
            d=float(np.hypot(q['x_m']-p['x_m'],q['y_m']-p['y_m']))
            if d<=max_projected_speed_m_s*dt:
                forward[i].append(k);backward[k].append(i)
    tracks=[]
    for i,p in enumerate(a):
        candidates=forward[i]
        row=dict(first_object_id=p['object_id'],second_object_id=None,state='UNKNOWN_ASSOCIATION',
                 projected_speed_m_s=None,delta_x_m=None,delta_y_m=None,
                 ir_bt_cooling_k_per_10min=None,ctt_cooling_k_per_10min=None,
                 cth_change_m_per_10min=None)
        if len(candidates)==1:
            k=candidates[0];q=b[k]
            if len(backward[k])==1:
                row['second_object_id']=q['object_id']
                if p['censored'] or q['censored']:
                    row['state']='UNKNOWN_EDGE_OR_MISSING_SUPPORT'
                else:
                    dx=q['x_m']-p['x_m'];dy=q['y_m']-p['y_m']
                    row.update(state='UNIQUE_KINEMATIC_CANDIDATE',delta_x_m=dx,delta_y_m=dy,
                               projected_speed_m_s=float(np.hypot(dx,dy)/dt),
                               ir_bt_cooling_k_per_10min=(p['bt_p10_k']-q['bt_p10_k'])*600/dt)
                    if p['ctt_p10_k'] is not None and q['ctt_p10_k'] is not None:
                        row['ctt_cooling_k_per_10min']=(p['ctt_p10_k']-q['ctt_p10_k'])*600/dt
                        row['cth_change_m_per_10min']=(q['cth_median_m']-p['cth_median_m'])*600/dt
        tracks.append(row)
    return dict(base,tracks=tracks,first_objects=a,second_objects=b,
                unassociated_second_objects=[b[k]['object_id'] for k in range(len(b))
                    if not (len(backward[k])==1 and len(forward[backward[k][0]])==1)])
