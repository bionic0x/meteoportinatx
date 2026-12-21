"""FCI V2 research correspondence: bounded scene translation and overlap graph.

No physical cell identity, native pixel quality, CTTH, or LI exposure certification.
The search and overlap thresholds are fixed experimental defaults, not fitted.
"""
import numpy as np
from scipy import ndimage
import li_fci_cell_tracking_shadow as v1

MAX_SHIFT=8
MIN_CORRELATION=.8
MIN_MARGIN=.01
MIN_SUPPORT=.9
EDGE_FRACTION=.15
MIN_IOU=.35
MIN_RETENTION=.5


def slices(n,d):
    return (slice(max(0,-d),min(n,n-d)),slice(max(0,d),min(n,n+d)))


def translation(a,b,va,vb,max_shift):
    v1.require(type(max_shift) is int and 0<=max_shift<=MAX_SHIFT,'search bound')
    scores=[]
    total=min(int(va.sum()),int(vb.sum()))
    if total==0:return dict(state='UNKNOWN_TRANSLATION',reason='EMPTY_SUPPORT')
    ry=min(max_shift,a.shape[0]-1);rx=min(max_shift,a.shape[1]-1)
    for dy in range(-ry,ry+1):
        ya,yb=slices(a.shape[0],dy)
        for dx in range(-rx,rx+1):
            xa,xb=slices(a.shape[1],dx)
            mask=va[ya,xa]&vb[yb,xb]
            n=int(mask.sum())
            if n<16 or n/total<MIN_SUPPORT:continue
            u=a[ya,xa][mask].astype(float);w=b[yb,xb][mask].astype(float)
            u-=u.mean();w-=w.mean()
            den=float(np.sqrt((u*u).sum()*(w*w).sum()))
            if den<=1e-12:continue
            scores.append((float((u*w).sum()/den),dy,dx,n/total))
    if not scores:return dict(state='UNKNOWN_TRANSLATION',reason='NO_SUPPORTED_CORRELATION')
    scores.sort(reverse=True)
    score,dy,dx,support=scores[0]
    margin=score-scores[1][0] if len(scores)>1 else None
    d=dict(state='UNKNOWN_TRANSLATION',score=score,margin=margin,support=support,
           candidate_row_shift=dy,candidate_column_shift=dx)
    if (ry and abs(dy)==ry) or (rx and abs(dx)==rx):d['reason']='SEARCH_BOUNDARY'
    elif score<MIN_CORRELATION or margin is None or margin<MIN_MARGIN:d['reason']='WEAK_OR_AMBIGUOUS_CORRELATION'
    else:d['state']='SCENE_TRANSLATION_CANDIDATE'
    return d


def shifted(labels,dy,dx):
    out=np.zeros_like(labels)
    ya,yb=slices(labels.shape[0],dy);xa,xb=slices(labels.shape[1],dx)
    out[yb,xb]=labels[ya,xa]
    return out


def graph(a,b,first,second,common,dy,dx):
    moved=shifted(a,dy,dx)
    av={o['object_id']:o for o in first};bv={o['object_id']:o for o in second}
    edges=[];forward={k:[] for k in av};backward={k:[] for k in bv}
    m=(moved>0)&(b>0)&common
    pairs,counts=np.unique(np.stack((moved[m],b[m]),axis=1),axis=0,return_counts=True)
    for (i,j),n in zip(pairs,counts):
        i=int(i);j=int(j);n=int(n)
        if i not in av or j not in bv:continue
        p,q=av[i]['pixels'],bv[j]['pixels']
        fa,fb=n/p,n/q;iou=n/(p+q-n)
        if max(fa,fb)<EDGE_FRACTION:continue
        e=dict(first=i,second=j,intersection=n,first_fraction=fa,second_fraction=fb,iou=iou)
        edges.append(e);forward[i].append(e);backward[j].append(e)
    tracks=[]
    for i,p in av.items():
        es=forward[i];row=dict(first_object_id=i,second_object_id=None,state='UNKNOWN_NO_OVERLAP',
           projected_speed_m_s=None,ir_bt_cooling_k_per_10min=None)
        if len(es)>1:row['state']='UNKNOWN_SPLIT'
        elif len(es)==1:
            e=es[0];j=e['second'];q=bv[j];row['second_object_id']=j;row['iou']=e['iou']
            if len(backward[j])>1:row['state']='UNKNOWN_MERGE'
            elif p['censored'] or q['censored'] or int(((moved==i)&common).sum())!=p['pixels']:
                row['state']='UNKNOWN_EDGE_OR_MISSING_SUPPORT'
            elif e['iou']<MIN_IOU or min(e['first_fraction'],e['second_fraction'])<MIN_RETENTION:
                row['state']='UNKNOWN_WEAK_OVERLAP'
            else:row['state']='UNIQUE_OVERLAP_CANDIDATE'
        tracks.append(row)
    return edges,tracks


def track(first,second,threshold_k=235.,min_pixels=4,max_shift=MAX_SHIFT):
    v1.require(np.isfinite(threshold_k) and 180<=threshold_k<=270 and
                type(min_pixels) is int and 1<=min_pixels<=1000 and
                type(max_shift) is int and 0<=max_shift<=MAX_SHIFT,'configuration')
    t0,x,y,a,va,c0=v1.scene(first);t1,x1,y1,b,vb,c1=v1.scene(second)
    dt=(t1-t0).total_seconds()
    v1.require(300<=dt<=900 and np.array_equal(x,x1) and np.array_equal(y,y1)
               and isinstance(first.get('grid_id'),str) and bool(first['grid_id'])
               and first['grid_id']==second.get('grid_id'),'adjacent exact common grid')
    common=va&vb
    result=dict(schema='fci-overlap-advection-shadow-v2',state='RESEARCH_ONLY',
        elapsed_seconds=dt,common_valid_fraction=float(common.mean()),threshold_k=threshold_k,
        minimum_pixels=min_pixels,max_shift_pixels=max_shift,translation=None,
        direct_edges=[],direct_tracks=[],advected_edges=[],advected_tracks=[],
        physical_cell_identity_verified=False,native_quality_verified=False,
        local_exposure_verified=False,li_parallax_applied=False,
        operational=False,ledger_eligible=False,lightning_jump=None)
    if common.mean()<.95:
        result['state']='UNKNOWN_COMMON_SUPPORT';return result
    oa=v1.objects(x,y,a,va,common,c0,threshold_k,min_pixels)
    ob=v1.objects(x,y,b,vb,common,c1,threshold_k,min_pixels)
    la,_=ndimage.label((a<=threshold_k)&common,structure=v1.CONNECTIVITY)
    lb,_=ndimage.label((b<=threshold_k)&common,structure=v1.CONNECTIVITY)
    result['first_objects']=oa;result['second_objects']=ob
    result['direct_edges'],result['direct_tracks']=graph(la,lb,oa,ob,common,0,0)
    motion=translation(a,b,va,vb,max_shift);result['translation']=motion
    if motion['state']=='SCENE_TRANSLATION_CANDIDATE':
        dy,dx=motion['candidate_row_shift'],motion['candidate_column_shift']
        result['advected_edges'],result['advected_tracks']=graph(la,lb,oa,ob,common,dy,dx)
    # Only overlap candidates receive projected centroid/BT diagnostics. Not physical velocity.
    av={p['object_id']:p for p in oa};bv={q['object_id']:q for q in ob}
    for rows in (result['direct_tracks'],result['advected_tracks']):
        for row in rows:
            if row['state']!='UNIQUE_OVERLAP_CANDIDATE':continue
            p=av[row['first_object_id']];q=bv[row['second_object_id']]
            row['projected_speed_m_s']=float(np.hypot(q['x_m']-p['x_m'],q['y_m']-p['y_m'])/dt)
            row['ir_bt_cooling_k_per_10min']=(p['bt_p10_k']-q['bt_p10_k'])*600/dt
    return result
