"""Pair S2 SCL by native tile across OSM ski areas and XEMA ground sites."""
import json,requests
from pathlib import Path
import numpy as np
from shapely.geometry import shape,Point
from shapely.ops import unary_union,transform
from shapely import contains_xy
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.windows import Window
from sat_bands import BANDS,surface
from collections import defaultdict

STATIONS={'Z9':(42.29265,1.71498),'Z3':(42.46605,1.7785),'DG':(42.39848,2.15517),
          'ZD':(42.32213,1.89716),'ZC':(42.42102,2.24593)}
DATES=['2026-12-15','2026-12-20']


def ground():
    for day in DATES+['2026-12-14','2026-02-15']:
        query=f"codi_variable='38' AND codi_estacio in ('Z9','Z3','DG','ZD','ZC') AND data_lectura between '{day}T08:00:00' and '{day}T15:00:00'"
        r=requests.get('https://analisi.transparenciacatalunya.cat/resource/nzvn-apee.json',params={'$where':query},timeout=35)
        r.raise_for_status()
        readings=defaultdict(list)
        for row in r.json():
            v=row.get('valor_lectura')
            if v is not None and float(v)>=0:
                readings[row['codi_estacio']+'_'+row.get('codi_estat','unknown')].append(float(v))
        print('OBS XEMA',day,json.dumps({k:[len(v),float(np.median(v))] for k,v in readings.items()}))


def fetch(s):
    url=s['assets']['scl']['href']
    if not url.startswith(('https://sentinel-cogs.s3.us-west-2.amazonaws.com/','https://sentinel-cogs.s3.amazonaws.com/')):
        raise ValueError('host')
    r=requests.get(url,timeout=60)
    r.raise_for_status()
    return MemoryFile(r.content)


def pair(site,polygon,tiles,scenes):
    options={}
    for s in scenes:
        d=s['properties']['datetime'][:10]
        if d not in DATES or not shape(s['geometry']).covers(polygon):continue
        tile=s['id'].split('_')[1]
        options.setdefault(tile,{})[d]=s
    choices=sorted(k for k in options if len(options[k])==2)
    if not choices: raise ValueError('no covering tile')
    chosen=options[choices[0]]
    frames=[]
    prior=None
    for day in DATES:
        s=chosen[day]
        with fetch(s) as mem, mem.open() as src:
            project=Transformer.from_crs(4326,src.crs,always_xy=True).transform
            p=transform(project,polygon)
            left,bottom,right,top=p.bounds
            i,j=src.index(left,top)
            b,r=src.index(right,bottom)
            if min(i,j)<0 or b>=src.height or r>=src.width: raise ValueError('outside')
            win=Window(j,i,r-j+1,b-i+1)
            t=src.window_transform(win)
            sig=(str(src.crs),tuple(t),win.width,win.height)
            if frames and sig!=prior: raise ValueError('grid mismatch')
            prior=sig
            frames.append(src.read(1,window=win))
            print('OBS SRC',site,day,s['id'])
    first,second=frames
    y,x=np.indices(first.shape)
    east,north=t*(x+.5,y+.5)
    inside=contains_xy(p,east,north)
    lo,la=Transformer.from_crs(prior[0],4326,always_xy=True).transform(east,north)
    z=np.full(first.shape,np.nan)
    for arr,inv in tiles.values():
        a,b=inv*(lo,la)
        ok=(a>=0)&(b>=0)&(a<arr.shape[1])&(b<arr.shape[0])
        z[ok]=arr[b[ok].astype(int),a[ok].astype(int)]
    common=inside & np.isin(first,[4,5,11]) & np.isin(second,[4,5,11])
    result={}
    for l,h in [(0,4000),*zip(BANDS,BANDS[1:])]:
        zone=inside&(z>=l)&(z<h)
        valid=zone&common
        result[f'{l}-{h}']=[int(w.sum()) for w in [zone,valid,valid&(first==11),valid&(second==11)]]
    print('OBS OSM',site,json.dumps(result))


def run():
    ground()
    tiles=surface()
    scenes=[]
    for d in DATES:
        q={'collections':'sentinel-2-l2a','bbox':'1.4,42.2,2.3,42.7','datetime':d+'T00:00:00Z/'+d+'T23:59:59Z','limit':100}
        r=requests.get('https://earth-search.aws.element84.com/v1/search',params=q,timeout=40)
        r.raise_for_status()
        scenes.extend(r.json()['features'])
    sites={}
    for path in Path('../docs/datos/innivacion/osm').glob('*.geojson'):
        polys=[shape(f['geometry']).buffer(0) for f in json.loads(path.read_text())['features']
               if f['geometry']['type'] in ('Polygon','MultiPolygon')]
        if polys:sites[path.stem]=unary_union(polys)
    for code,(lat,lon) in STATIONS.items():
        x,y=Transformer.from_crs(4326,32631,always_xy=True).transform(lon,lat)
        sites[code]=transform(Transformer.from_crs(32631,4326,always_xy=True).transform,Point(x,y).buffer(150))
    for k,p in sites.items():
        try:pair(k,p,tiles,scenes)
        except Exception as e: print('OBS OMIT',k,type(e).__name__)


if __name__=='__main__':
    run()