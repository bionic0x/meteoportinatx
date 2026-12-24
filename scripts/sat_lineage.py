"""Link consecutive FCI minima using motion-compensated apparent positions."""
import math
from datetime import datetime
from collections import Counter
if __package__:
    from .sat01_li import distance
    from .sat03_motion import correct
else:
    from sat01_li import distance
    from sat03_motion import correct


def km(a,b):
    return distance(a[1],a[0],b[1],b[0])


def candidate(cell, previous, radius=5., margin=2.):
    if not cell.get('src') or not cell.get('motion'):
        return None
    ds = sorted((km(cell['src'],p['xy']),i) for i,p in enumerate(previous))
    if not ds or ds[0][0]>radius:
        return None
    if len(ds)>1 and ds[1][0]-ds[0][0]<margin:
        return None
    return ds[0][1]


def link(pairs, heights=None, radius=5.):
    """No inheritance across gaps, unresolved merges or splits. Heights in km."""
    result=[]
    prev=[]
    last=None
    counter=0
    for stamp,group in sorted(pairs.items(),key=lambda x:datetime.fromisoformat(x[0])):
        t=datetime.fromisoformat(stamp)
        if t.utcoffset() is None:
            raise ValueError('UTC offset required')
        now=t.timestamp()
        if last is None or not 570<=now-last<=630:
            prev=[]
        cells=group['cells']
        requests=[candidate(c,prev,radius) for c in cells]
        freq=Counter(requests)
        current=[]
        for i,(c,j) in enumerate(zip(cells,requests)):
            source=prev[j] if j is not None and freq[j]==1 else None
            if source is None:
                counter+=1
            h=(heights or {}).get(stamp,{}).get(str(i))
            if h is not None and (not math.isfinite(h) or not 0<h<=22):
                h=None
            geo=correct(*c['xy'],h) if h is not None else None
            speed=None
            if source and geo and source['corrected']:
                speed=3600*km(geo,source['corrected'])/(now-last)
            row=dict(time=stamp,index=i,id=source['id'] if source else counter,
                     age=source['age']+1 if source else 1,xy=c['xy'],height_km=h,
                     corrected=geo,speed_kmh=speed,
                     delta_k10=(c['motion'] or {}).get('cooling_k_10min'),
                     stable_flashes=c['count'])
            current.append(row)
        result.extend(current)
        last,prev=now,current
    return result
