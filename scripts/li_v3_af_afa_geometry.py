"""Native AF/AFA sparse geolocation diagnostic; never a local exposure mask."""
import argparse
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import h5py
import numpy as np
from pyproj import CRS

import li_v3_sparse_accumulation as sparse
from li_fci_geometry_shadow import Geometry

CAP=64*1024**2
NS='{http://www.eumetsat.int/sip}'
SITE=(1.51803,39.11365)
EPOCH=datetime(2000,1,1,tzinfo=timezone.utc)


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def native_members(path,expected):
    require(re.fullmatch('[a-f0-9]{64}',expected) and path.is_file() and
            not path.is_symlink() and 0<path.stat().st_size<=CAP,'archive identity')
    with path.open('rb') as f:
        raw=f.read(CAP+1)
    require(len(raw)<=CAP and sha(raw)==expected,'archive hash')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        require(4<=len(names)<=6 and len(set(names))==len(names) and
                all(i.file_size<=CAP and not i.is_dir() for i in infos) and
                sum(i.file_size for i in infos)<=2*CAP and z.testzip() is None,'ZIP inventory/CRC')
        bodies=[n for n in names if '-CHK-BODY-' in n and n.endswith('.nc')]
        trails=[n for n in names if '-CHK-TRAIL-' in n and n.endswith('.nc')]
        require(len(bodies)==len(trails)==1,'single body and trailer required')
        required={'manifest.xml','EOPMetadata.xml',*bodies,*trails}
        require(required<=set(names),'required members')
        extra=set(names)-required
        require(not extra or (len(extra)==2 and all(re.fullmatch(r'(?:quicklooks/)?[^/]+-QCK-IMAGE-[^/]+\.(?:jpg|png)',n) for n in extra)
                and sum(n.startswith('quicklooks/') and n.endswith('.png') for n in extra)==1
                and sum('/' not in n and n.endswith('.jpg') for n in extra)==1),'unexpected auxiliary members')
        manifest=z.read('manifest.xml')
        require(len(manifest)<=1024**2 and not re.search(br'<!\s*(DOCTYPE|ENTITY)',manifest,re.I),'manifest bounds')
        root=ET.fromstring(manifest)
        require(root.tag==NS+'informationPackage','manifest identity')
        entries={};auxiliary=set()
        for obj in root.findall(NS+'dataSection/'+NS+'dataObject'):
            name=obj.findtext(NS+'path')
            check=obj.find(NS+'checksum')
            if name not in bodies+trails:
                require(name not in auxiliary and check is None,'unexpected auxiliary manifest entry')
                if name in extra and name.endswith('.jpg'):
                    require(obj.findtext(NS+'fileType')=='Browse' and obj.findtext(NS+'format')=='JPEG' and
                            int(obj.findtext(NS+'size'))==len(z.read(name)),'browse member identity')
                elif name=='quicklooks':
                    quick=[n for n in extra if n.startswith('quicklooks/')]
                    require(len(quick)==1 and obj.findtext(NS+'fileType')=='Other' and
                            obj.findtext(NS+'format')=='FILESYSTEM' and
                            int(obj.findtext(NS+'size'))==sum(len(z.read(n)) for n in extra),'quicklook aggregate identity')
                else:raise ValueError('unexpected manifest member')
                auxiliary.add(name);continue
            require(name not in entries and check is not None and
                    check.attrib.get('algorithm')=='md5','manifest member identity')
            data=z.read(name)
            require(int(obj.findtext(NS+'size'))==len(data) and
                    hashlib.md5(data,usedforsecurity=False).hexdigest()==check.text,'manifest member integrity')
            entries[name]=data
        require(set(entries)==set(bodies+trails) and auxiliary==({'quicklooks',*([n for n in extra if n.endswith('.jpg')])} if extra else set()),'manifest completeness')
        return bodies[0],entries[bodies[0]],trails[0],entries[trails[0]]


def scalar(attrs,key):
    a=np.asarray(attrs[key])
    require(a.size==1 and a.dtype.kind in 'iuf' and np.isfinite(a).all(),'numeric scalar attribute')
    return float(a.item())


def text_attr(obj,key):
    return sparse.text_attr(obj,key)


def axis(h,key):
    d=h[key]
    require(text_attr(d,'units')=='radian' and text_attr(d,'axis')==key.upper() and
            np.array_equal(d.attrs['valid_range'],[1,sparse.GRID]),'native axis identity')
    scale,offset=(scalar(d.attrs,k) for k in ('scale_factor','add_offset'))
    require(1e-5<abs(scale)<1e-4 and abs(offset)<.2,'unsupported angle packing')
    return scale,offset


def decode(path,expected,kind):
    bn,body,tn,trail=native_members(path,expected)
    with h5py.File(io.BytesIO(trail),'r') as h:
        require(text_attr(h,'type')==kind and text_attr(h,'data_source')=='LI' and
                text_attr(h,'component1')=='CHK' and text_attr(h,'component2')=='TRAIL' and
                text_attr(h,'count_in_repeat_cycle')=='0002' and
                text_attr(h,'processed_count_in_repeat_cycle')=='0002','trailer identity')
        d=h['available_body_chunks']
        require(isinstance(h.get('available_body_chunks',getlink=True),h5py.HardLink) and
                isinstance(d,h5py.Dataset) and not d.is_virtual and not d.external and
                d.shape==(1,) and d.asstr()[0]==bn,'trailer body inventory')
        support=[text_attr(h,k) for k in ('time_coverage_start','time_coverage_end')]
    with h5py.File(io.BytesIO(body),'r') as h:
        require(text_attr(h,'type')==kind and text_attr(h,'source')=='LI' and
                [text_attr(h,k) for k in ('time_coverage_start','time_coverage_end')]==support,'body identity')
        t=h['accumulation_start_times']
        require(text_attr(t,'units')=='seconds since 2000-01-01 00:00:00.0','time units')
        times=sparse.dataset(h,'accumulation_start_times',sparse.MAX_WINDOWS)
        offsets=sparse.dataset(h,'accumulation_offsets',sparse.MAX_WINDOWS)
        x,y=(sparse.dataset(h,k,sparse.MAX_ROWS) for k in ('x','y'))
        values=sparse.dataset(h,sparse.FIELDS[kind],sparse.MAX_ROWS)
        warnings={k:sparse.dataset(h,k,sparse.MAX_WINDOWS) for k in sparse.WARNINGS}
        rows=sparse.sparse_windows(times,offsets,x,y,values,warnings)
        start,end=[datetime.strptime(s,'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc) for s in support]
        require((end-start).total_seconds()==600 and np.array_equal(times,
                (start-EPOCH).total_seconds()+np.arange(20)*30),'native time support')
        aux=sparse.dataset(h,'auxiliary_dataset_status',64)
        require(aux.size>0 and np.isin(aux,[0,1,2]).all(),'auxiliary status')
        require(isinstance(h.get('mtg_geos_projection',getlink=True),h5py.HardLink),'projection identity')
        p=h['mtg_geos_projection']
        require(isinstance(p,h5py.Dataset) and p.shape==() and
                not p.is_virtual and not p.external and text_attr(p,'grid_mapping_name')=='geostationary','projection shape')
        require(text_attr(h[sparse.FIELDS[kind]],'grid_mapping')=='mtg_geos_projection','field projection')
        cf={k:scalar(p.attrs,k) for k in ('perspective_point_height','semi_major_axis',
              'semi_minor_axis','latitude_of_projection_origin','longitude_of_projection_origin')}
        cf.update(grid_mapping_name='geostationary',sweep_angle_axis=text_attr(p,'sweep_angle_axis'))
        axes=[axis(h,k) for k in ('x','y')]
    return dict(times=times,offsets=offsets,x=x,y=y,cf=cf,axes=axes,support=support,
        rows=rows,body_sha256=sha(body),trail_sha256=sha(trail),auxiliary_clear=bool((aux==0).all()))


def geometry(x,y,cf,axes):
    require(cf['sweep_angle_axis']=='y','unsupported sweep')
    g=Geometry(CRS.from_cf(cf))
    (sx,ox),(sy,oy)=axes
    require(sx<0<sy,'unsupported native axis orientation')
    lon,lat=g.to_geo.transform((x*sx+ox)*g.h,(y*sy+oy)*g.h)
    good=np.isfinite(lon)&np.isfinite(lat)
    px,py=g.xy(*SITE)
    cx=int(np.rint((px/g.h-ox)/sx));cy=int(np.rint((py/g.h-oy)/sy))
    require(1<=cx<=sparse.GRID and 1<=cy<=sparse.GRID,'site outside grid')
    gx,gy=(cx*sx+ox)*g.h,(cy*sy+oy)*g.h
    area=g.area(gx,gy,abs(sx)*g.h,abs(sy)*g.h)
    _,_,dist=g.geod.inv(np.full(good.sum(),SITE[0]),np.full(good.sum(),SITE[1]),lon[good],lat[good])
    require(np.isfinite(dist).all(),'nonfinite geodesic')
    return good,dist,dict(site_grid_column=cx,site_grid_row=cy,site_pixel_area_m2=area,
                        projected_spacing_m=[abs(sx)*g.h,abs(sy)*g.h])


def audit(af,afsha,afa,afasha):
    a=decode(af,afsha,'AF');b=decode(afa,afasha,'AFA')
    require(a['cf']==b['cf'] and a['axes']==b['axes'] and a['support']==b['support'] and
            all(np.array_equal(a[k],b[k]) for k in ('times','offsets','x','y')),'unmatched sparse pair')
    good,dist,site=geometry(a['x'],a['y'],a['cf'],a['axes'])
    full=np.full(len(good),np.nan);full[good]=dist
    bins=[]
    for i,(lo,hi) in enumerate(zip(a['offsets'],np.r_[a['offsets'][1:],len(good)])):
        d=full[lo:hi]
        bins.append(dict(start_seconds_since_2000=float(a['times'][i]),
            sparse_rows=int(hi-lo),projectable_rows=int(good[lo:hi].sum()),
            unresolved_geometry_rows=int((~good[lo:hi]).sum()),
            projectable_centres_within_50km=int((d<=50000).sum()),
            reported_warnings_clear=bool(a['rows'][i]['reported_warnings_clear'] and b['rows'][i]['reported_warnings_clear']),
            local_exposure_verified=False))
    result=dict(schema='li-af-afa-native-geometry-v1',state='DIAGNOSTIC_ONLY',
        original_zip_sha256={'AF':afsha,'AFA':afasha},
        native_support=a['support'],projection=a['cf'],axis_scale_offset=a['axes'],site_geometry=site,
        matched_sparse_rows=len(good),projectable_rows=int(good.sum()),
        unresolved_geometry_rows=int((~good).sum()),windows=bins,
        both_auxiliary_status_clear=a['auxiliary_clear'] and b['auxiliary_clear'],
        nearest_projectable_centre_m=float(dist.min()) if dist.size else None,
        manifest_md5_verified=True,provider_authenticity_verified=False,
        local_exposure_verified=False,physical_flash_density=None,lightning_jump=None,
        operational=False,ledger_eligible=False)
    result['receipt_sha256']=sha(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode())
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--af',type=Path,required=True);p.add_argument('--af-sha256',required=True)
    p.add_argument('--afa',type=Path,required=True);p.add_argument('--afa-sha256',required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    require(not (root/'.git').exists() or all(root not in x.resolve().parents and root!=x.resolve()
        for x in (a.af,a.afa,a.out)),'private inputs/outputs outside checkout')
    r=audit(a.af,a.af_sha256,a.afa,a.afa_sha256)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='windows'},indent=2))


if __name__=='__main__':main()
