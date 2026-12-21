"""Paired MODIS snow albedo in OSM envelopes. No extrapolation across dates."""
import time
from pathlib import Path
import numpy as np
import json
from shapely import contains_xy
from shapely.geometry import shape
from shapely.ops import unary_union
from sat_snow import process,crop
from sat_bands import coords
from sat_h10_surface import observed,shortwave


def common_albedo(zone,grids):
    result={'cells':int(zone.sum()),'common':0}
    valid=zone.copy()
    for name in ['MOD10A1','MYD10A1']:
        if name not in grids:
            return result
        n,q,a=grids[name]
        valid &= (n>0)&(n<=100)&np.isin(q,[0,1])&(a>=1)&(a<=100)
    result['common']=int(valid.sum())
    for name,(_,_,a) in grids.items():
        result[name]=dict(albedo_n=int(valid.sum()),
                          albedo=float(np.median(a[valid])/100) if valid.any() else None)
    return result


def run():
    i,j,roi=crop(2400)
    lat,lon=coords(2400,(i,j),roi.shape)
    zones={}
    for path in Path('../docs/datos/innivacion/osm').glob('*.geojson'):
        polygons=[shape(g['geometry']).buffer(0) for g in json.loads(path.read_text())['features']
                  if g['geometry']['type'] in ('Polygon','MultiPolygon')]
        if polygons:
            zones[path.stem]=roi & contains_xy(unary_union(polygons),lon,lat)
    dates=['01-15','02-01','02-15','03-15','04-15','01-24','02-05','02-10',
           '02-20','02-25','03-05','03-10','03-20','03-25','04-05','04-10','12-01']
    for d in dates:
        day='2026-'+d
        grids={}
        for name in ('MOD10A1','MYD10A1'):
            for attempt in range(2):
                try:
                    info,data,origin=process(name,day,include_arrays=True)
                    if origin!=(i,j):raise ValueError('grid mismatch')
                    grids[name]=data
                    print('OBS GRANULE',day,name,info['source'],info['sha256'])
                    break
                except StopIteration:
                    break
                except Exception:
                    if not attempt: time.sleep(2)
        if len(grids)!=2:
            print('OBS NOPAIR',day)
            continue
        for site,m in zones.items():
            raw=common_albedo(m,grids)
            r=observed({day:{site:raw}},day,site)
            print('OBS SURFACE',day,site,json.dumps([raw,r,shortwave(r,100)],allow_nan=False))


if __name__=='__main__':
    run()