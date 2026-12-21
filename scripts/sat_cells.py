"""Experimental retrospective matches. Never generate an operational warning."""
import numpy as np
from scipy.ndimage import minimum_filter
if __package__:
    from .sat01_li import distance
    from .sat03_motion import correct, track
else:
    from sat01_li import distance
    from sat03_motion import correct, track


def candidates(field, lon, lat):
    """Cold local minima within 55 km, separated by at least 12 km."""
    a = np.where(np.isfinite(field) & (field > 0), field, np.inf)
    ys, xs = np.where((a <= 235) & (a == minimum_filter(a, 5)))
    peaks = []
    for y, x in sorted(zip(ys, xs), key=lambda p: a[p]):
        if distance(39.11, 1.52, lat[y,x], lon[y,x]) > 55:
            continue
        if all(distance(lat[y,x], lon[y,x], lat[i,j], lon[i,j]) >= 12 for i,j in peaks):
            peaks.append((y,x))
    return peaks


def assign(locations, flash, radius=18, gap=4):
    ds = sorted((distance(*flash, lat, lon), i) for i,(lon,lat) in enumerate(locations))
    if not ds or ds[0][0] > radius:
        return 'outside'
    if len(ds)>1 and ds[1][0]-ds[0][0] < gap:
        return 'ambiguous'
    return ds[0][1]


def analyze(prev, field, lon, lat, end, flashes):
    before, oldlon, oldlat, start = prev
    dt = end-start
    if not 570 <= dt <= 630 or any(x.shape!=y.shape or not np.allclose(x,y,atol=.0001,rtol=0)
                                  for x,y in [(lon,oldlon),(lat,oldlat)]):
        raise ValueError('incompatible scenes')
    cells = []
    for y,x in candidates(field,lon,lat):
        mask = np.zeros(field.shape,bool)
        mask[y,x] = True
        m = track(before,field,dt,centers=mask)
        xy = float(lon[y,x]),float(lat[y,x])
        src = None if not m else (float(oldlon[y-m['dy_px'],x-m['dx_px']]),
                                  float(oldlat[y-m['dy_px'],x-m['dx_px']]))
        cells.append(dict(xy=xy,src=src,k=float(field[y,x]),motion=m,count=0))
    stats = dict(outside=0,ambiguous=0,untracked=0,sensitive=0,matched=0)
    for t,la,lo in flashes:
        if not start<=t<end:
            raise ValueError('flash outside pair')
        q = (t-start)/dt
        centers = [c['xy'] if not c['src'] else tuple((1-q)*a+q*b for a,b in zip(c['src'],c['xy']))
                   for c in cells]
        labels = [assign([correct(*p,h) for p in centers],(la,lo)) for h in (8,12,16)]
        key = labels[1]
        if len(set(labels))>1:
            key='sensitive'
        elif isinstance(key,int):
            if cells[key]['motion']:
                cells[key]['count']+=1
                key='matched'
            else:
                key='untracked'
        stats[key]+=1
    return dict(stats=stats,cells=cells)
