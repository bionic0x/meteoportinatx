"""Experimental B/C mosaics with explicit GSHHS candidate ocean provenance."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import Affine
from rasterio.windows import Window
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import Polygon, box
from shapely.ops import transform, unary_union

RECEIPT_SHA = '5191a9f5bac76b74dc727445450355cf19c93044c72fbf588c76f66474778548'
GRIDS = {'B': 'c02a6eb70a7a78efebe5adf3ade626eb75390e170bb8b3f36136a2c28f5326a0',
         'C': '4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a'}
COAST = {'gshhs_i.dat': 'ad5e6fcb424b9d6bf86c396d4d982ddf0392fcb9d568b3716e3434f04a733e5d',
         'gshhsmeta_i.dat': '7fded55ecd6c2467a93ed9900410524539588193b9e48141e97fa46aa5da9aa4'}
N = 3600
DX = 1/N


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_land(directory):
    for name, expected in COAST.items():
        require(sha(directory/name)==expected, 'GSHHS identity mismatch: '+name)
    data = (directory/'gshhs_i.dat').read_bytes()
    polygons = []
    for line in (directory/'gshhsmeta_i.dat').read_text().splitlines():
        level, _, n, south, north, offset, _, _ = line.split()
        if int(level)!=1 or float(north)<36 or float(south)>43:
            continue
        coords = np.frombuffer(data, dtype='<f4', count=2*int(n), offset=int(offset)).reshape(-1,2)
        if coords[:,0].max() < -2 or coords[:,0].min() > 7:
            continue
        poly = make_valid(Polygon(coords)).intersection(box(-2,36,7,43))
        if not poly.is_empty:
            polygons.append(poly)
    require(bool(polygons), 'Empty land inventory')
    project = Transformer.from_crs(4326,32631,always_xy=True).transform
    return transform(project,unary_union(polygons)), project


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tiles','egm96','egm2008','gshhs','out'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    require(sha(a.tiles/'inventory_receipt.json') == RECEIPT_SHA, 'Inventory receipt hash mismatch')
    inventory = json.loads((a.tiles/'inventory_receipt.json').read_text())
    land, project = read_land(a.gshhs)
    transformers = {}
    for k,path in [('B',a.egm96),('C',a.egm2008)]:
        require(sha(path)==GRIDS[k], 'Geoid grid identity mismatch '+k)
        require(not any(c.isspace() for c in str(path.resolve())), 'Whitespace in geoid path')
        transformers[k] = Transformer.from_pipeline(f'+proj=pipeline +step +proj=vgridshift +grids={path.resolve()} +multiplier=1')
    rows = [r for r in inventory['tiles'] if r['domain']=='PORTINATX']
    require(len(rows)==15 and {(r['lat'],r['lon']) for r in rows}=={(i,j) for i in range(38,41) for j in range(5)},'Unexpected tile lattice')
    sources = {}
    for row in rows:
        i,j = row['lat'],row['lon']
        native = Affine(DX,0,j-DX/2,0,-DX,i+1+DX/2)
        if row['status']=='GLO30_LISTED':
            path = a.tiles/row['file']
            if not path.exists():
                path = a.tiles/(row['file']+'.tiff')
            require(sha(path)==row['sha256'] and path.stat().st_size==row['bytes'],'Tile identity mismatch')
            with rasterio.open(path) as src:
                require(src.shape==(N,N) and src.count==1 and src.crs.to_epsg()==4326 and src.transform.almost_equals(native,1e-10),'Tile grid mismatch')
            sources[i,j] = path
        else:
            require(row['status']=='ABSENT_BOTH_UNRESOLVED','Unexpected missing-tile status')
            tile = transform(project,box(j-DX/2,i+DX/2,j+1-DX/2,i+1+DX/2))
            distance = tile.distance(land)
            require(tile.intersection(land).area==0 and distance>=1000,'Candidate ocean not separated from mapped land')
            row['gshhs_distance_to_land_m'] = distance
            sources[i,j] = None
    a.out.mkdir(parents=True,exist_ok=False)
    grid = Affine(DX,0,-DX/2,0,-DX,41+DX/2)
    profile = dict(driver='GTiff', width=5*N,height=3*N,count=1,crs='EPSG:4326',transform=grid,
                   tiled=True,blockxsize=256,blockysize=256,compress='deflate',BIGTIFF='YES')
    paths = {k:a.out/f'PORTINATX_DEM_{k}.tif' for k in GRIDS}
    maskpath = a.out/'PORTINATX_DEM_provenance.tif'
    results = []
    with rasterio.open(paths['B'],'w',**profile,dtype='float32',nodata=-32768,predictor=3) as db, rasterio.open(paths['C'],'w',**profile,dtype='float32',nodata=-32768,predictor=3) as dc, rasterio.open(maskpath,'w',**profile,dtype='uint8',nodata=0) as dm:
        for k,d in [('B',db),('C',dc)]:
            d.update_tags(AREA_OR_POINT='Point',vertical_reference='counterfactual H_EGM2008 + N96' if k=='B' else 'WGS84 ellipsoidal candidate H_EGM2008 + N2008',operational='false',geoid_sha256=GRIDS[k])
        dm.update_tags(AREA_OR_POINT='Point',legend='1=original GLO30;2=GSHHS intermediate candidate ocean;0=unknown')
        for row in rows:
            i,j = row['lat'],row['lon']
            src = rasterio.open(sources[i,j]) if sources[i,j] is not None else None
            lo,hi = float('inf'),-float('inf')
            try:
                for rr in range(0,N,256):
                    hh = min(256,N-rr)
                    x,y = np.meshgrid(j+np.arange(N)*DX,i+1-(rr+np.arange(hh))*DX)
                    h = src.read(1,window=Window(0,rr,N,hh),masked=True).astype('float64') if src else np.zeros((hh,N),dtype='float64')
                    require(not np.ma.getmaskarray(h).any() and np.isfinite(h).all(),'Invalid source elevation')
                    h = np.asarray(h)
                    outwin = Window(j*N,(40-i)*N+rr,N,hh)
                    corrections = {}
                    for k,ds in [('B',db),('C',dc)]:
                        _,_,n = transformers[k].transform(x,y,np.zeros_like(x),errcheck=True)
                        require(np.isfinite(n).all(),'Invalid geoid correction')
                        ds.write((h+n).astype('float32'),1,window=outwin)
                        corrections[k] = n
                    delta = corrections['C']-corrections['B']
                    lo,hi = min(lo,float(delta.min())),max(hi,float(delta.max()))
                    dm.write(np.full((hh,N),1 if src else 2,dtype='uint8'),1,window=outwin)
            finally:
                if src:
                    src.close()
            results.append(dict(lat=i,lon=j,provenance=1 if sources[i,j] else 2,delta_geoid_range_m=[lo,hi],land_distance_m=row.get('gshhs_distance_to_land_m')))
            print('TILE_COMPLETE',i,j,lo,hi,flush=True)
    counts = {1:0,2:0}
    with rasterio.open(maskpath) as m,rasterio.open(paths['B']) as b,rasterio.open(paths['C']) as c:
        require(b.transform==c.transform==m.transform==grid and b.shape==c.shape==m.shape==(3*N,5*N),'Mosaic grid mismatch')
        for _,w in m.block_windows(1):
            mask = m.read(1,window=w)
            require(np.isin(mask,[1,2]).all(),'Unknown mosaic provenance')
            for k in counts:
                counts[k] += int(np.count_nonzero(mask==k))
            for d in (b,c):
                vals = d.read(1,window=w,masked=True)
                require(not np.ma.getmaskarray(vals).any() and np.isfinite(vals).all(),'Incomplete mosaic readback')
    receipt = dict(schema='sar-dem-bc-candidate-v1',created_utc=datetime.now(timezone.utc).isoformat(),inventory_sha256=RECEIPT_SHA,geoid_sha256=GRIDS,gshhs_sha256=COAST,shape=[3*N,5*N],transform=list(grid),source_counts=counts,tiles=results,minimum_candidate_ocean_distance_m=1000,high_resolution_coast_verified=False,full_scene_operator_extent_verified=False,datum_verified=False,snap_replay_verified=False,operational=False,ledger_eligible=False,output_sha256={f.name:sha(f) for f in [*paths.values(),maskpath]})
    (a.out/'mosaic_receipt.json').write_text(json.dumps(receipt,indent=2,allow_nan=False))
    files = sorted(a.out.iterdir())
    (a.out/'SHA256SUMS').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in files))
    print('SAR_DEM_BC_CANDIDATES_COMPLETE',json.dumps(receipt['source_counts']),flush=True)


if __name__=='__main__':
    main()
