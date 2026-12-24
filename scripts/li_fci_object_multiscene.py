"""Research-only native-grid object and multi-scene topology.

A correlated patch and mask intersection are proposals, not physical identity.
No source acquisition, alerts, or operational promotion.
"""
from datetime import datetime, timedelta
import numpy as np
from scipy import ndimage
import li_fci_multicentre as motion

THRESHOLD_K=235.
MIN_PIXELS=4
MAX_OBJECTS=64
MAX_PIXELS=500_000
EDGE_FRACTION=.15
MIN_IOU=.35
MIN_RETENTION=.5
CONNECTIVITY=ndimage.generate_binary_structure(2,1)


def require(ok,why):
    if not ok:
        raise ValueError(why)


def scene(ir,roi):
    a=np.asarray(ir,dtype=float)
    require(a.ndim==2 and a.shape==roi.shape and roi.dtype==np.dtype(bool)
            and 0<a.size<=MAX_PIXELS,'bounded native grid')
    valid=np.isfinite(a)&(a>=150)&(a<=350)
    labels,n=ndimage.label(valid&(a<=THRESHOLD_K),structure=CONNECTIVITY)
    require(n<=MAX_OBJECTS,'object cap; abstain rather than truncate')
    objects={}
    for i,sl in enumerate(ndimage.find_objects(labels),1):
        mask=labels[sl]==i
        if mask.sum()<MIN_PIXELS:continue
        yy,xx=np.where(mask)
        y,x=yy+sl[0].start,xx+sl[1].start
        anchor=int(np.argmin(a[y,x]))
        border=bool(np.any((y==0)|(x==0)|(y==a.shape[0]-1)|(x==a.shape[1]-1)))
        censored=border or bool(np.any(ndimage.binary_dilation(labels==i,structure=CONNECTIVITY)&~valid))
        objects[i]=dict(y=y,x=x,pixels=len(y),anchor=(int(y[anchor]),int(x[anchor])),
                        core=bool(roi[y,x].any()),censored=censored)
    return a,valid,labels,objects


def edges_for(obj,labels,valid,dy,dx,targets):
    y,x=obj['y']+dy,obj['x']+dx
    if np.any((y<0)|(x<0)|(y>=labels.shape[0])|(x>=labels.shape[1])):return []
    if not valid[y,x].all():return []
    ids,counts=np.unique(labels[y,x],return_counts=True)
    out=[]
    for j,n in zip(ids,counts):
        j,n=int(j),int(n)
        if j not in targets:continue
        p,q=obj['pixels'],targets[j]['pixels']
        fa,fb=n/p,n/q
        if max(fa,fb)<EDGE_FRACTION:continue
        out.append(dict(target=j,intersection=n,source_fraction=fa,target_fraction=fb,
                        iou=n/(p+q-n)))
    return out


def pair(before,after,roi,seconds):
    require(598<=seconds<=602,'consecutive scenes required')
    a,va,la,oa=scene(before,roi)
    b,vb,lb,ob=scene(after,roi)
    require(a.shape==b.shape,'grid shape')
    direct=[];advected=[];diagnostics=[]
    for i,obj in oa.items():
        # Direct topology is descriptive, not a velocity estimate.
        for e in edges_for(obj,lb,vb,0,0,ob):
            direct.append(dict(source=i,**e))
        row=dict(source=i,state='UNKNOWN_LOCAL_CORRELATION',core=obj['core'])
        if obj['censored']:
            row['state']='UNKNOWN_CENSORED';diagnostics.append(row);continue
        y,x=obj['anchor']
        # Existing matcher returns source coordinates relative to target patch.
        forward=motion.match(b,a,y,x)
        if forward is None:
            diagnostics.append(row);continue
        reverse=motion.match(a,b,forward['y'],forward['x'])
        if reverse is None or max(abs(reverse['y']-y),abs(reverse['x']-x))>1:
            diagnostics.append(row);continue
        dy,dx=forward['y']-y,forward['x']-x
        es=edges_for(obj,lb,vb,dy,dx,ob)
        row.update(state='LOCAL_PROPOSAL',dy_px=dy,dx_px=dx,
                   correlation=forward['correlation'],reverse_correlation=reverse['correlation'])
        diagnostics.append(row)
        for e in es:
            advected.append(dict(source=i,**e))
    # Topology is deliberately reported separately for direct and advected masks.
    def topology(edges):
        outgoing={i:[] for i in oa};incoming={j:[] for j in ob}
        for e in edges:
            outgoing[e['source']].append(e);incoming[e['target']].append(e)
        return outgoing,incoming
    fd,bd=topology(direct)
    f,bk=topology(advected)
    links=[]
    for e in advected:
        i,j=e['source'],e['target']
        state='UNIQUE_OBJECT_PROPOSAL'
        if len(f[i])>1 or len(fd[i])>1:state='UNKNOWN_SPLIT'
        elif len(bk[j])>1 or len(bd[j])>1:state='UNKNOWN_MERGE'
        elif oa[i]['censored'] or ob[j]['censored']:state='UNKNOWN_CENSORED'
        elif e['iou']<MIN_IOU or min(e['source_fraction'],e['target_fraction'])<MIN_RETENTION:
            state='UNKNOWN_WEAK_OVERLAP'
        links.append(dict(**e,state=state))
    return dict(direct_edges=direct,local_edges=links,diagnostics=diagnostics,
                direct_splits=[i for i in fd if len(fd[i])>1],
                direct_merges=[j for j in bd if len(bd[j])>1],
                local_splits=[i for i in f if len(f[i])>1],
                local_merges=[j for j in bk if len(bk[j])>1],
                physical_identity_verified=False,operational=False)


def sequence(frames,roi):
    require(3<=len(frames)<=12,'bounded sequence of at least three scenes')
    grid=frames[0]['grid_id']
    require(isinstance(grid,str) and bool(grid),'explicit native grid identity')
    times=[]
    x=np.asarray(frames[0]['x_m']);y=np.asarray(frames[0]['y_m'])
    require(x.ndim==y.ndim==1 and roi.shape==(len(y),len(x)) and
            np.isfinite(x).all() and np.isfinite(y).all(),'native coordinate axes')
    require(all(np.all(np.diff(v)>0) or np.all(np.diff(v)<0) for v in (x,y)),'monotone axes')
    for f in frames:
        require(f['grid_id']==grid and np.array_equal(f['x_m'],x) and np.array_equal(f['y_m'],y),'grid changed')
        t=datetime.fromisoformat(f['time_utc'].replace('Z','+00:00'))
        require(t.utcoffset()==timedelta(0),'UTC time identity')
        times.append(t)
    require(all(598<=(b-a).total_seconds()<=602 for a,b in zip(times,times[1:])),'sequence gap')
    results=[pair(a['ir'],b['ir'],roi,(t1-t0).total_seconds())
             for a,b,t0,t1 in zip(frames,frames[1:],times,times[1:])]
    # Extend only unique one-to-one proposals; never bridge ambiguous events.
    active={};finished=[]
    for k,r in enumerate(results):
        following={}
        for e in r['local_edges']:
            if e['state']!='UNIQUE_OBJECT_PROPOSAL':continue
            i,j=e['source'],e['target']
            chain=active.pop(i,[(k,i)])
            following[j]=chain+[(k+1,j)]
        finished.extend(active.values())
        active=following
    finished.extend(active.values())
    chains=[c for c in finished if len(c)>=3]
    return dict(schema='fci-object-multiscene-shadow-v1',pairs=results,chains=chains,
                native_quality_verified=False,physical_identity_verified=False,
                operational=False,ledger_eligible=False)
