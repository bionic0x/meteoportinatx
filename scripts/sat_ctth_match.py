"""Read CTTH sampled at FCI minima, use heights only on physical common support."""
import json
from datetime import datetime
import math
if __package__:
    from .sat_cells import assign
    from .sat03_motion import correct
else:
    from sat_cells import assign
    from sat03_motion import correct


def parse(lines,pairs):
    heights={}
    for line in lines:
        if not line.startswith('OBS CTH '):
            continue
        _,_,stamp,name,raw=line.split(' ',4)
        readings=json.loads(raw)
        if stamp in heights or len(readings)!=len(pairs[stamp]['cells']):
            raise ValueError('CTTH frame alignment')
        heights[stamp]={}
        for i,both in enumerate(readings):
            # East-positive geographic x maps to negative FCI scan angle.
            h,k,status,processing,method=both[0][:5]
            if (h is not None and 0<h<=20000 and k is not None and 150<=k<=340
                    and None not in [status,processing,method]):
                heights[stamp][str(i)]=h/1000
    return heights


def label(cells,heights,q,lat,lon):
    if not 0<=q<1:
        raise ValueError('Outside pair')
    if len(heights)!=len(cells):
        return 'incomplete'
    locations=[]
    for i,c in enumerate(cells):
        h=heights[str(i)]
        if not math.isfinite(h) or not 0<h<=20:
            return 'incomplete'
        xy=c['xy']
        if c['src']:
            xy=tuple((1-q)*a+q*b for a,b in zip(c['src'],xy))
        locations.append(correct(*xy,h))
    key=assign(locations,(lat,lon))
    if isinstance(key,int) and not cells[key]['motion']:
        return 'untracked'
    return str(key)


def replay(pairs,heights):
    import eumdac,io,zipfile
    from netCDF4 import Dataset
    import sat01_li as li
    from sat_dana import download
    from collections import Counter
    stamps=sorted(pairs)
    start=datetime.fromisoformat(stamps[0]).timestamp()-600
    end=datetime.fromisoformat(stamps[-1]).timestamp()
    c=eumdac.DataStore(li.oauth_token()).get_collection(li.COLLECTION)
    blocks=[]
    for p in c.search(dtstart=li.utc(start-600),dtend=li.utc(end+600)):
        with zipfile.ZipFile(io.BytesIO(download(p))) as z:
            for i in z.infolist():
                if 'BODY' in i.filename and i.filename.endswith('.nc'):
                    if i.file_size>64*1024**2: raise ValueError('oversize LI')
                    with Dataset('li',memory=z.read(i)) as nc:
                        blocks.append(li.decode(nc))
    events={(i,u):(a,b) for _,_,rows in blocks for i,u,a,b in rows
            if li.distance(39.11,1.52,a,b)<=10}
    for stamp in stamps:
        stop=datetime.fromisoformat(stamp).timestamp()
        cursor=start
        for a,b,_ in sorted(blocks):
            if a<=cursor: cursor=max(cursor,b)
        if cursor<stop or not 570<=stop-start<=630:
            raise ValueError('coverage')
        counts=Counter(label(pairs[stamp]['cells'],heights.get(stamp,{}),
                             (u-start)/(stop-start),a,b)
                       for (_,u),(a,b) in events.items() if start<=u<stop)
        if sum(counts.values())!=sum(pairs[stamp]['stats'].values()):
            raise ValueError('LI replay changed')
        print('OBS JOIN',stamp,json.dumps(counts))
        start=stop


if __name__=='__main__':
    with open('Pares-LI.json') as f: pairs=json.load(f)
    with open('CTTH.txt') as f: heights=parse(f,pairs)
    if set(heights)!=set(pairs):
        raise SystemExit('Incomplete CTTH frames')
    replay(pairs,heights)