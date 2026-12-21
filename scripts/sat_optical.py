"""Research-only narrowband proxy. No calibration or operational H10 override."""
import json
from pathlib import Path
import numpy as np
import rasterio,requests
from rasterio.windows import Window
from rasterio.enums import Resampling
from shapely.geometry import shape
from shapely.ops import unary_union,transform
from shapely import contains_xy
from pyproj import Transformer

WEIGHTS={'blue':.356,'red':.130,'nir':.373,'swir16':.085,'swir22':.072}


def raster(asset):
    url=asset['href']
    if not url.startswith('https://sentinel-cogs.s3.us-west-2.amazonaws.com/'):
        raise ValueError('unknown source')
    return rasterio.open(url)


def observe(p,scene):
    assets=scene['assets']
    with raster(assets['scl']) as src:
        crs=src.crs
        geometry=transform(Transformer.from_crs(4326,crs,always_xy=True).transform,p)
        left,bottom,right,top=geometry.bounds
        i,j=src.index(left,top)
        b,r=src.index(right,bottom)
        if min(i,j)<0 or b>=src.height or r>=src.width: raise ValueError('bounds')
        win=Window(j,i,r-j+1,b-i+1)
        t=src.window_transform(win)
        scl=src.read(1,window=win)
    y,x=np.indices(scl.shape)
    east,north=t*(x+.5,y+.5)
    inside=contains_xy(geometry,east,north)
    mask=inside & (scl==11)
    value=np.full(scl.shape,-.0018)
    offset=0.
    for band,w in WEIGHTS.items():
        asset=assets[band]
        meta=asset['raster:bands'][0]
        with raster(asset) as src:
            factor=int(round(t.a/src.transform.a))
            high=Window(j*factor,i*factor,win.width*factor,win.height*factor)
            if src.crs!=crs or factor not in (1,2) or not (src.window_transform(high)*rasterio.Affine.scale(factor)).almost_equals(t):
                raise ValueError('unmatched grid')
            raw=src.read(1,window=high)
        blocks=raw.reshape(scl.shape[0],factor,scl.shape[1],factor)
        mask &= (blocks!=meta['nodata']).all(axis=(1,3))
        reflectance=blocks.mean(axis=(1,3))*meta['scale']+meta.get('offset',0)
        value+=w*reflectance
        offset+=w*meta.get('offset',0)
    return t,crs,inside,mask,value,offset


def main():
    scenes={}
    for day in ['2026-12-15','2026-12-20']:
        q={'collections':'sentinel-2-l2a','bbox':'1.4,42.2,2.3,42.7','datetime':day+'T00:00:00Z/'+day+'T23:59:59Z','limit':100}
        r=requests.get('https://earth-search.aws.element84.com/v1/search',params=q,timeout=40)
        r.raise_for_status()
        scenes.update({s['id']:s for s in r.json()['features']})
    for site,ids in json.loads(Path('optical-targets.json').read_text()).items():
        try:
            path=Path('../docs/datos/innivacion/osm')/(site+'.geojson')
            p=unary_union([shape(g['geometry']).buffer(0) for g in json.loads(path.read_text())['features']
                           if g['geometry']['type'] in ('Polygon','MultiPolygon')])
            a,b=[observe(p,scenes[key]) for key in ids]
            if a[:2]!=b[:2] or not np.array_equal(a[2],b[2]): raise ValueError('alignment')
            mask=a[3]&b[3]&(a[4]>0)&(a[4]<=1)&(b[4]>0)&(b[4]<=1)
            print('OBS OPTICAL',site,json.dumps(dict(total=int(a[2].sum()),samples=int(mask.sum()),
                  proxy=[np.percentile(v[4][mask],[25,50,75]).tolist() if mask.any() else None for v in [a,b]],
                  offsets=[a[5],b[5]],source=ids)))
        except Exception as e:
            print('OBS OMIT',site,type(e).__name__)


if __name__=='__main__':
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',GDAL_HTTP_TIMEOUT='20',
                      GDAL_HTTP_MAX_RETRY='1',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif'):
        main()