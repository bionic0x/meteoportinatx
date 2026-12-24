"""Native h18v04 common pixels and MODIS snow albedo in terrain bands."""
import json
import numpy as np

SITES = {"Masella": (42.34972, 1.90056), "La Molina": (42.336787, 1.941682),
         "Grau Roig": (42.532427, 1.700215)}
BANDS = (0,1500,1800,2100,2400,4000)


def coords(n, origin, shape, dy=0, dx=0):
    i,j = np.indices(shape)
    lat = 50-(i+origin[0]+.5+dy)*10/n
    lon = (j+origin[1]+.5+dx)*10/n/np.cos(np.deg2rad(lat))
    return lat,lon


def surface():
    import requests
    from rasterio.io import MemoryFile
    tiles = {}
    for east in (1,2):
        k = f"Copernicus_DSM_COG_10_N42_00_E{east:03}_00_DEM"
        r = requests.get(f"https://copernicus-dem-30m.s3.amazonaws.com/{k}/{k}.tif",timeout=90)
        r.raise_for_status()
        with MemoryFile(r.content) as mem, mem.open() as ds:
            tiles[east] = ds.read(1,masked=True).astype(float).filled(np.nan), ~ds.transform
    return tiles


def terrain(tiles, n, origin, shape):
    total = np.zeros(shape)
    count = np.zeros(shape,int)
    for dy in (-.4,-.2,0,.2,.4):
        for dx in (-.4,-.2,0,.2,.4):
            lat,lon = coords(n,origin,shape,dy,dx)
            for arr,inv in tiles.values():
                x,y = inv*(lon,lat)
                inside = (x>=0)&(y>=0)&(x<arr.shape[1])&(y<arr.shape[0])
                vals = arr[y[inside].astype(int),x[inside].astype(int)]
                total[inside] += np.nan_to_num(vals)
                count[inside] += np.isfinite(vals)
    return np.divide(total,count,out=np.full(shape,np.nan),where=count>=20)


def masks(n, origin, roi, z):
    lat,lon = coords(n,origin,roi.shape)
    yield "total",roi & np.isfinite(z)
    for a,b in zip(BANDS,BANDS[1:]):
        yield str(a),roi & (z>=a) & (z<b)
    for name,(y,x) in SITES.items():
        d = np.hypot((lat-y)*111.2,(lon-x)*111.2*np.cos(np.deg2rad(y)))
        yield name,roi & (d<=1.5) & np.isfinite(z)


def common(region, arrays):
    valid = region.copy()
    for ndsi,qa,_ in arrays:
        if qa.shape!=region.shape or ndsi.shape!=region.shape:
            raise ValueError('grid mismatch')
        valid &= (ndsi>=0)&(ndsi<=100)&np.isin(qa,[0,1])
    return [int(region.sum()),int(valid.sum()),
            [int(np.count_nonzero(valid & (v[0]>0))) for v in arrays] if valid.any() else None]


def albedo(region, values):
    n,q,a=values
    good=region & (n>0)&(n<=100)&np.isin(q,[0,1])&(a>=1)&(a<=100)
    return [int(region.sum()),int(good.sum()),float(np.median(a[good])/100) if good.any() else None]


def run():
    from sat_snow import process,crop
    tiles=surface()
    incomplete=False
    for n in (3000,2400):
        i,j,roi=crop(n)
        origin=(int(i),int(j))
        z=terrain(tiles,n,origin,roi.shape)
        if np.isfinite(z[roi]).mean()<.99:
            raise ValueError('DEM coverage')
        zones=dict(masks(n,origin,roi,z))
        dates=[f'2026-12-{d}' for d in range(13,20)] if n==3000 else [
            '2026-01-15','2026-02-01','2026-02-15','2026-03-15','2026-04-15',
            '2026-11-25','2026-12-01','2026-12-15','2026-12-17']
        for sensor in (['VJ110A1'] if n==3000 else ['MOD10A1','MYD10A1']):
            records={}
            for day in dates:
                try:
                    meta,vals,loc=process(sensor,day,include_arrays=True)
                except Exception as e:
                    incomplete=True
                    print('OBS GAP',sensor,day,type(e).__name__)
                    continue
                if loc!=origin: raise ValueError('grid origin')
                records[day]=vals
                print('OBS META',meta['source'],meta['sha256'])
                if n==2400:
                    print('OBS ALB',sensor,day,json.dumps({k:albedo(m,vals) for k,m in zones.items()}))
            if n==3000:
                for days in [[a,b] for a,b in zip(dates,dates[1:])]+[dates,[dates[0],dates[-1]],dates[:3]]:
                    if all(d in records for d in days):
                        print('OBS PAIR',','.join(days),json.dumps({k:common(m,[records[d] for d in days]) for k,m in zones.items()}))

    if incomplete:
        raise SystemExit('Some inputs missing, retain partial diagnostics only')


if __name__=='__main__':
    run()