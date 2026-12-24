"""Experimental native-grid multi-centre tracking with conservative abstention."""
import math
import numpy as np

RADIUS=7
LIMIT=10
MAX_CENTRES=8
SEPARATION=15
MIN_SCORE=.8
MIN_VALID=.9


def require(ok,message):
    if not ok:
        raise ValueError(message)


def patch(a,y,x):
    return a[y-RADIUS:y+RADIUS+1,x-RADIUS:x+RADIUS+1]


def valid_patch(a):
    return np.isfinite(a)&(a>0)


def match(source,target,y,x):
    # Match the target-centred patch to source offsets.
    margin=RADIUS+LIMIT
    if min(y,x,target.shape[0]-1-y,target.shape[1]-1-x)<margin:
        return None
    b=patch(target,y,x)
    scores=[]
    for dy in range(-LIMIT,LIMIT+1):
        for dx in range(-LIMIT,LIMIT+1):
            a=patch(source,y+dy,x+dx)
            good=valid_patch(a)&valid_patch(b)
            if good.mean()<MIN_VALID or not good[RADIUS,RADIUS]:
                continue
            u,v=a[good],b[good]
            if min(u.std(),v.std())<1:
                continue
            score=float(np.corrcoef(u,v)[0,1])
            if math.isfinite(score):
                scores.append((score,dy,dx,float(np.median(v-u))))
    if not scores:
        return None
    score,dy,dx,delta=max(scores)
    if score<MIN_SCORE or max(abs(dx),abs(dy))>=LIMIT:
        return None
    if any(s>score-.02 and max(abs(i-dy),abs(j-dx))>2 for s,i,j,_ in scores):
        return None
    return dict(y=int(y+dy),x=int(x+dx),correlation=score,delta=delta)


def centres(ir,roi):
    # Deterministic cold local minima, spatial non-maximum suppression.
    valid=roi&valid_patch(ir)&(ir<=245)
    ys,xs=np.where(valid)
    order=sorted(zip(ys.tolist(),xs.tolist()),key=lambda p:(ir[p],p))
    chosen=[]
    for y,x in order:
        neighbourhood=ir[max(0,y-1):y+2,max(0,x-1):x+2]
        good=valid_patch(neighbourhood)
        if ir[y,x]>neighbourhood[good].min():
            continue
        if any(max(abs(y-i),abs(x-j))<SEPARATION for i,j in chosen):
            continue
        chosen.append((y,x))
        if len(chosen)==MAX_CENTRES:
            break
    return chosen


def analyze(before,after,roi,seconds):
    require(before.ndim==2 and before.shape==after.shape==roi.shape and
            roi.dtype==np.dtype('bool') and 598<=seconds<=602,'pair shape/time')
    chosen=centres(after,roi)
    tracks=[]
    rejected=0
    for y,x in chosen:
        old=match(before,after,y,x)
        if old is None:
            rejected+=1
            continue
        back=match(after,before,old['y'],old['x'])
        if back is None or max(abs(back['y']-y),abs(back['x']-x))>1:
            rejected+=1
            continue
        if any(max(abs(old['y']-t['old_y']),abs(old['x']-t['old_x']))<SEPARATION for t in tracks):
            rejected+=1
            continue
        tracks.append(dict(y=y,x=x,old_y=old['y'],old_x=old['x'],
                           dy_px=y-old['y'],dx_px=x-old['x'],
                           correlation=old['correlation'],reverse_correlation=back['correlation'],
                           cooling_k_10min=old['delta']*600/seconds))
    return dict(state='RESEARCH_MATCHES' if tracks else 'UNKNOWN_MOTION',
                candidate_centres=len(chosen),accepted=len(tracks),rejected=rejected,
                tracks=tracks,operational=False)


def regions(first,second,seconds):
    require(set(first)==set(second),'halo field identity')
    result={}
    for region in ('portinatx','pirineo'):
        keys=[region+'_'+k for k in ('lon','lat','roi')]
        require(all(k in first for k in keys),'both full native halos required')
        require(all(np.array_equal(first[k],second[k]) for k in keys),'native grid changed')
        result[region]=analyze(first[region+'_ir'],second[region+'_ir'],first[region+'_roi'],seconds)
    return result
