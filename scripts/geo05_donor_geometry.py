"""Frozen donor geometry for below-terrain GEO05 targets; no thermodynamics."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import struct
from pathlib import Path
import zipfile

PINS={
    'glo':(44272,'0eef9144e2ae0b5c558976017a4c9d816a945bb38e1537f6d8eef41bed086b90'),
    'geoid':(105801,'30467e954e1fec60b0a02f16953e45299a00c562d765ce311978fe6be49d5dcb'),
    'parent':(29110,'5f629be91f24f16e0881a537bef60bb09142fde5c49700a00cf482d4e84837e3'),
    'retry':(4599,'209a5a3a81eae80644adba045cc41cbb984d9e01a0cf25b8d769f0deecf747f1')}
DOMAINS={'haute-ariege':'ax','aran':'baqueira'}
GRIDS=('001','0025')
CYCLE='2026-12-20T12:00:00Z'
RADII=(2,3,5,8)
OFFSETS=(0,2,10)


def opened(path,kind):
    b=path.read_bytes()
    if (len(b),sha256(b).hexdigest())!=PINS[kind]:raise ValueError('archive identity '+kind)
    z=zipfile.ZipFile(path)
    if len(z.namelist())!=len(set(z.namelist())) or z.testzip() is not None:
        z.close();raise ValueError('archive CRC')
    return z


def terrain(parent,retry):
    import numpy as np
    from rasterio.io import MemoryFile
    out={}
    for path,kind in ((parent,'parent'),(retry,'retry')):
        with opened(path,kind) as z:
            d=json.loads(z.read('receipt.json'))
            for r in d['rows']:
                if r['field']!='terrain' or r['domain'] not in DOMAINS or r['state']!='GRIB_CAPTURED':continue
                site=DOMAINS[r['domain']];grid=r['grid'];k=site,grid
                if k in out or grid not in GRIDS or r['cycle']!=CYCLE or r['lead_h']!=0 or r['height_m'] is not None:raise ValueError('field identity')
                b=z.read(r['file'])
                if (len(b),sha256(b).hexdigest())!=(r['bytes'],r['sha256']):raise ValueError('field digest')
                with MemoryFile(b) as mf,mf.open() as ds:
                    t=ds.tags(1);step=.01 if grid=='001' else .025
                    if ds.count!=1 or t['GRIB_ELEMENT']!='DIST' or t['GRIB_UNIT']!='[m]' or t['GRIB_SHORT_NAME']!='0-SFC' or t['GRIB_REF_TIME']!='1797768000' or t['GRIB_VALID_TIME']!=t['GRIB_REF_TIME'] or t['GRIB_FORECAST_SECONDS']!='0':raise ValueError('GRIB metadata')
                    if abs(ds.transform.a-step)>1e-8 or abs(ds.transform.e+step)>1e-8 or ds.transform.b or ds.transform.d:raise ValueError('grid spacing')
                    a=ds.read(1);cells={}
                    for i,j in np.ndindex(a.shape):
                        x,y=ds.xy(i,j);cell=round(y,6),round(x,6);h=float(a[i,j]);w,s,e,n=r['bbox_lonlat']
                        if cell in cells or not s-1e-6<=cell[0]<=n+1e-6 or not w-1e-6<=cell[1]<=e+1e-6 or not -500<h<9000:raise ValueError('terrain value or geometry')
                        cells[cell]=h
                    out[k]=cells
    if set(out)!={(s,g) for s in DOMAINS.values() for g in GRIDS}:raise ValueError('terrain roster')
    return out


def triangle(lat,lon,z,donors,radius,offset):
    """Strictly bounded donor triangle. Coordinates local tangent approximation."""
    import numpy as np
    from scipy.spatial import Delaunay,QhullError
    selected=[];xy=[]
    for (y,x),h in sorted(donors.items()):
        a=(x-lon)*111.195*math.cos(math.radians(lat));b=(y-lat)*111.195
        if 10+offset<=z-h<=625-offset and math.hypot(a,b)<=radius:
            selected.append(((y,x),h));xy.append((a,b))
    if len(xy)<3:return None,len(xy)
    try:
        mesh=Delaunay(np.asarray(xy));i=int(mesh.find_simplex([[0.,0.]])[0])
    except QhullError:return None,len(xy)
    if i<0:return None,len(xy)
    w=mesh.transform[i,:2].dot(-mesh.transform[i,2]);w=np.r_[w,1-w.sum()]
    if min(w)<=1e-9:return None,len(xy)
    return [{'cell':selected[j][0],'terrain_m':selected[j][1],'height_agl_m':z-selected[j][1],'weight':float(v),'distance_km':float(np.linalg.norm(xy[j]))} for j,v in zip(mesh.simplices[i],w)],len(xy)


def replay(glo,geoid,parent,retry):
    with opened(glo,'glo') as f:a=json.loads(f.read('receipt.json'))
    with opened(geoid,'geoid') as f:b=json.loads(f.read('receipt.json'))
    if a['schema']!='geo05-glo30-672-shadow/1' or b['schema']!='geo05-egm96-hypothesis-witness/1' or b['source_sha256']!=PINS['glo'][1] or b['arome_vertical_datum_verified'] is not False:raise ValueError('source contract')
    rr={r['osm_id']:r for r in a['rows']};ss={r['osm_id']:r for r in b['rows']}
    if len(rr)!=672 or len(ss)!=672 or set(rr)!=set(ss):raise ValueError('candidate roster')
    grids=terrain(parent,retry);rows=[];checked=0
    for k,r in rr.items():
        q=ss[k];site=r['site'];lat=r['lat'];lon=r['lon'];z=q['egm96_hypothesis_m']
        if (site,lat,lon,r['dem']['z_m'])!=(q['site'],q['lat'],q['lon'],q['egm2008_m']):raise ValueError('candidate identity')
        for g in GRIDS:
            m=r['models'][g];h=grids[site,g][tuple(m['cell'])]
            rounded=struct.unpack('f',struct.pack('f',m['native_terrain_m']))[0]
            if h!=rounded or abs(z-m['native_terrain_m']-q['grids'][g]['hypothetical_agl_m'])>1e-6:raise ValueError('frozen terrain parity')
            checked+=1
        if not all(q['grids'][g]['hypothetical_agl_m']<0 for g in GRIDS):continue
        scenarios={}
        for g in GRIDS:
            scenarios[g]={}
            for offset in OFFSETS:
                for radius in RADII:
                    tri,n=triangle(lat,lon,z,grids[site,g],radius,offset)
                    scenarios[g][f'{radius}km/{offset}m']={'eligible_donors':n,'triangle':tri,'geometric_support':tri is not None}
        rows.append({'osm_id':k,'site':site,'lat':lat,'lon':lon,'hypothetical_z_m':z,'scenarios':scenarios,'state':'UNKNOWN','temperature_c':None,'wet_bulb_c':None})
    if Counter(r['site'] for r in rows)!={'ax':13,'baqueira':162}:raise ValueError('below-both roster')
    summary={}
    for site in ('ax','baqueira','all'):
        a=[r for r in rows if site=='all' or r['site']==site];summary[site]={}
        for offset in OFFSETS:
            for radius in RADII:
                key=f'{radius}km/{offset}m';summary[site][key]={g:sum(r['scenarios'][g][key]['geometric_support'] for r in a) for g in GRIDS}
                summary[site][key]['union']=sum(any(r['scenarios'][g][key]['geometric_support'] for g in GRIDS) for r in a)
    return {'schema':'geo05-donor-geometry/1','sources':{k:v[1] for k,v in PINS.items()},'candidate_terrain_checks':checked,'native_cells':{s+'/'+g:len(v) for (s,g),v in grids.items()},'summary':summary,'rows':rows,'datum_verified':False,'donor_profiles_verified':False,'regime_verified':False,'operational':False,'note':'EGM96 hypothetical geometry only. Radius and altitude bounds are experimental; no extrapolation, no temperature output, no claim of 001 vertical profile availability.'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('glo','geoid','parent','retry','out'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();d=replay(a.glo,a.geoid,a.parent,a.retry)
    with a.out.open('x',encoding='utf-8') as f:json.dump(d,f,sort_keys=True,allow_nan=False,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in d.items() if k!='rows'},sort_keys=True))
