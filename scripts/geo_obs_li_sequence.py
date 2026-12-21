"""Research-only EUMETSAT MTI1 LFL cycle replay. No operational all-clear.
Archive inputs must be privately retained; catalogue MD5 is an integrity check,
not authentication of an untrusted catalogue. Never extracts ZIP members to disk.
"""
import argparse
import hashlib
import io
import json
import re
import stat
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET

import h5py
import numpy as np
from pyproj import Geod

MAX_ZIP = 16 * 1024**2
MAX_UNPACKED = 64 * 1024**2
MAX_ROWS = 2_000_000
MAX_PRODUCTS = 7
EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
RADII = (10, 25, 50, 80, 100, 160, 250, 500, 1000)
BOX = (1.42, 39.06, 1.64, 39.22)
SITE = (1.51803, 39.11365)
FIELDS = ('flash_id', 'flash_time', 'latitude', 'longitude',
          'flash_filter_confidence', 'flash_duration', 'number_of_groups', 'number_of_events')
PRODUCT = re.compile(r'W_XX-EUMETSAT-Darmstadt,IMG\+SAT,MTI1\+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_\d{14}_L2PF_OPE_(\d{14})_(\d{14})_N__O_(\d{4})_0000')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def parse_utc(s):
    require(isinstance(s, str) and s.endswith('Z'), 'UTC Z required')
    return datetime.fromisoformat(s[:-1] + '+00:00')


def catalogue(raw):
    """Owner-supplied rendered copy; strict query identity, all seven entries."""
    require(len(raw) <= 8*1024**2, 'catalogue size')
    def pairs(xs):
        d = {}
        for k, v in xs:
            require(k not in d, 'duplicate JSON key')
            d[k] = v
        return d
    s = raw.decode('utf-8-sig').strip()
    if s.startswith('```'):
        lines = s.splitlines()
        require(lines[0] in ('```', '```json') and lines[-1] == '```', 'copy wrapper')
        s = '\n'.join(lines[1:-1])
    d = json.loads(s, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    q = d['queries']['request']
    require(d['type']=='FeatureCollection' and d['startIndex']==0 and len(q)==1, 'catalogue identity')
    q = q[0]
    require(q['eo:parentIdentifier']=='EO:EUM:DAT:0691', 'wrong collection')
    a,b = parse_utc(q['time:start']),parse_utc(q['time:end'])
    require(0 < (b-a).total_seconds() <= 3600, 'query limit')
    rows = d['features']
    require(type(d['totalResults']) is int and d['totalResults']==len(rows) and 0<len(rows)<=MAX_PRODUCTS, 'incomplete or over-limit catalogue')
    plans=[]
    for r in rows:
        p=r['properties']; name=r['id']; m=PRODUCT.fullmatch(name)
        require(r['type']=='Feature' and m is not None and p['identifier']==name and p['parentIdentifier']=='EO:EUM:DAT:0691', 'product identity')
        start,end=map(parse_utc,p['date'].split('/'))
        require(start.strftime('%Y%m%d%H%M%S')==m[1] and end.strftime('%Y%m%d%H%M%S')==m[2]
                and (end-start).total_seconds()==600 and start<b and end>a, 'cycle identity/time')
        md5=p['extraInformation']['md5']
        require(isinstance(md5,str) and re.fullmatch('[a-f0-9]{32}',md5), 'MD5 missing')
        plans.append(dict(product=name, md5=md5, start=start.isoformat(), end=end.isoformat(), cycle=m[3]))
    plans.sort(key=lambda p:p['start'])
    require(len({p['product'] for p in plans})==len(plans) and len({p['start'] for p in plans})==len(plans),'duplicate catalogue cycle')
    return dict(query_start=a.isoformat(),query_end=b.isoformat(),catalogue_sha256=hashlib.sha256(raw).hexdigest(),products=plans)


def member(h,k):
    require(isinstance(h.get(k,getlink=True),h5py.HardLink), 'nonlocal HDF5 link')
    d=h[k]
    require(isinstance(d,h5py.Dataset) and not d.is_virtual and not d.external,'unsupported HDF5 storage')
    return d


def attr(h,k):
    return h.attrs[k].decode('ascii')


def identity(h,p):
    require(all(attr(h,k)==v for k,v in [('source','LI'),('type','LFL'),('platform','MTI1'),('coverage','FD')]),'native identity')
    require(attr(h,'repeat_cycle_in_day')==p['cycle'],'cycle mismatch')
    for key in ('start','end'):
        require(attr(h,'time_coverage_'+key)==datetime.fromisoformat(p[key]).strftime('%Y%m%d%H%M%S'),'native interval mismatch')


def decode_chunk(h,remaining):
    d={k:member(h,k) for k in FIELDS}
    ids=d['flash_id']
    require(ids.ndim==1 and ids.shape[0]<=remaining and ids.dtype.kind=='u','row cap or invalid ID')
    require(all(v.shape==ids.shape and v.dtype.kind in 'iuf' for v in d.values()),'unaligned fields')
    require(d['flash_time'].attrs['units']==b'seconds since 2000-01-01 00:00:00.0' and d['flash_time'].attrs['time_standard']==b'UTC','time units')
    require(d['latitude'].attrs['units']==b'degrees_north' and d['longitude'].attrs['units']==b'degrees_east','coordinates units')
    require(d['flash_duration'].attrs['units']==b'ms','duration units')
    out={}
    for k,v in d.items():
        x=v[:]
        ok=np.isfinite(x)
        for a in ('_FillValue','missing_value'):
            for fill in np.asarray(v.attrs.get(a,[])).ravel():
                ok &= x!=fill
        require(ok.all(),'nonfinite/fill flash record')
        if k in ('latitude','longitude','flash_filter_confidence'):
            scale=float(np.asarray(v.attrs['scale_factor']).item()); offset=float(np.asarray(v.attrs['add_offset']).item())
            require(np.isfinite(scale) and scale>0 and np.isfinite(offset),'packing')
            out[k]=x.astype(np.float64)*scale+offset
        else:
            if k!='flash_time':
                require(x.dtype.kind=='u','unexpected integer type')
            require('scale_factor' not in v.attrs and 'add_offset' not in v.attrs,'unexpected packing')
            out[k]=x
    require((abs(out['latitude'])<=90).all() and (abs(out['longitude'])<=180).all(),'invalid coordinates')
    c=out['flash_filter_confidence'];require(((c>=0)&(c<=1+1e-6)).all(),'confidence range')
    warnings={k:int(member(h,k)[()]) for k in ('l1b_geolocation_warning','l1b_missing_warning','l1b_radiometric_warning')}
    aux=member(h,'auxiliary_dataset_status'); trunc=member(h,'truncated_flashes')
    require(aux.ndim==1 and aux.size<=64 and trunc.ndim==1 and trunc.size<=MAX_ROWS,'quality shape')
    return out,dict(warnings=warnings,aux_status=aux[:].tolist(),truncated=int(trunc.size))


def audit_product(path,p):
    require(path.name==p['product']+'.zip' and 0<path.stat().st_size<=MAX_ZIP,'filename/size')
    raw=path.read_bytes()
    require(hashlib.md5(raw).hexdigest()==p['md5'],'catalogue MD5 mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist(); names=[i.filename for i in infos]
        require(len(names)<=64 and len(set(names))==len(names) and sum(i.file_size for i in infos)<=MAX_UNPACKED,'archive bounds')
        for i in infos:
            q=PurePosixPath(i.filename)
            require(not q.is_absolute() and '..' not in q.parts and '\\' not in i.filename and not stat.S_ISLNK(i.external_attr>>16) and not i.flag_bits&1,'archive entry')
        require(z.testzip() is None,'CRC')
        bodies=[n for n in names if 'CHK-BODY' in n and n.endswith('.nc')]
        trailers=[n for n in names if 'CHK-TRAIL' in n and n.endswith('.nc')]
        require(1<=len(bodies)<=16 and len(trailers)==1 and set(bodies+trailers)=={n for n in names if n.endswith('.nc')},'chunk layout')
        manifest=z.read('manifest.xml')
        require(len(manifest)<1024**2 and b'<!DOCTYPE' not in manifest.upper() and b'<!ENTITY' not in manifest.upper(),'XML manifest')
        hashes={}
        for obj in ET.fromstring(manifest).findall('.//{*}dataObject'):
            ck=obj.find('{*}checksum')
            if ck is None:continue
            n=obj.findtext('{*}path');require(n not in hashes and ck.get('algorithm')=='md5','checksum schema')
            b=z.read(n);require(len(b)==int(obj.findtext('{*}size')) and hashlib.md5(b).hexdigest()==ck.text,'manifest mismatch')
            hashes[n]=ck.text
        require(set(hashes)==set(bodies+trailers),'manifest coverage')
        with h5py.File(io.BytesIO(z.read(trailers[0])),'r') as t:
            identity(t,p); available=member(t,'available_body_chunks')
            require(available.ndim==1 and available.size==len(bodies),'trailer count')
            order=available.asstr()[:].tolist();require(len(set(order))==len(order) and set(order)==set(bodies),'trailer body names')
        chunks=[];quality=[];nrows=0
        for name in order:
            with h5py.File(io.BytesIO(z.read(name)),'r') as h:
                identity(h,p); fields,q=decode_chunk(h,MAX_ROWS-nrows)
                nrows+=len(fields['flash_id']);chunks.append(fields);quality.append(q)
        data={k:np.concatenate([c[k] for c in chunks]) for k in FIELDS}
    ids=data['flash_id'];require(len(np.unique(ids))==len(ids),'duplicate ID within product')
    a=(datetime.fromisoformat(p['start'])-EPOCH).total_seconds();b=(datetime.fromisoformat(p['end'])-EPOCH).total_seconds()
    t=data['flash_time'];strict=(t>=a)&(t<b)
    lat,lon=data['latitude'],data['longitude'];w,s,e,n=BOX
    _,_,dist=Geod(ellps='WGS84').inv(np.full(len(lat),SITE[0]),np.full(len(lat),SITE[1]),lon,lat) if len(lat) else (None,None,np.empty(0))
    bbox=(lon>=w)&(lon<=e)&(lat>=s)&(lat<=n)
    result={**p,'state':'NATIVE_DIAGNOSTIC_ONLY','sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'body_chunks':len(bodies),'manifest_md5':hashes,'flash_rows':len(ids),'strict_cycle_rows':int(strict.sum()),'before_cycle':int((t<a).sum()),'after_cycle':int((t>=b).sum()),'all_rows_bbox':int(bbox.sum()),'strict_bbox':int((bbox&strict).sum()),'strict_radii_km':{str(r):int(((dist<=r*1000)&strict).sum()) for r in RADII},'nearest_all_rows_m':float(dist.min()) if len(dist) else None,'groups':int(data['number_of_groups'].sum()),'events':int(data['number_of_events'].sum()),'quality':quality,'local_pixel_coverage_verified':False}
    return result,data


def compare_adjacent(a,b):
    """Identity overlap is diagnostic, NOT authority to remove a flash.
    ID scope across products is not certified. Check identical full decoded rows
    and IDs separately, with no spatial/temporal fuzzy matching or removal.
    """
    shared,ia,ib=np.intersect1d(a['flash_id'],b['flash_id'],assume_unique=True,return_indices=True)
    same=np.ones(len(shared),dtype=bool)
    for k in FIELDS[1:]:same &= a[k][ia]==b[k][ib]
    return {'shared_ids':len(shared),'identical_full_rows_with_shared_id':int(same.sum()),'shared_ids_different_fields':int((~same).sum()),'dedup_applied':False}


def replay(cat_raw,directory):
    plan=catalogue(cat_raw);reports=[];adj=[];prev=None;prev_p=None
    for p in plan['products']:
        path=directory/(p['product']+'.zip')
        if not path.is_file():
            reports.append({**p,'state':'MISSING_NOT_ZERO'});prev=None;prev_p=None;continue
        try:r,data=audit_product(path,p)
        except Exception as exc:
            reports.append({**p,'state':'UNKNOWN','error_type':type(exc).__name__,'reason':str(exc)[:160] if isinstance(exc,ValueError) else None});prev=None;prev_p=None;continue
        reports.append(r)
        if prev is not None and prev_p['end']==p['start']:
            adj.append({'previous':prev_p['cycle'],'next':p['cycle'],**compare_adjacent(prev,data)})
        prev,prev_p=data,p
    contiguous=all(x['end']==y['start'] for x,y in zip(plan['products'],plan['products'][1:]))
    query_covered=contiguous and plan['products'][0]['start']<=plan['query_start'] and plan['products'][-1]['end']>=plan['query_end']
    complete=all(r['state']=='NATIVE_DIAGNOSTIC_ONLY' for r in reports)
    report={'catalogue_sha256':plan['catalogue_sha256'],'query_start':plan['query_start'],'query_end':plan['query_end'],'catalogue_cycles':len(reports),'decoded_cycles':sum(r['state']=='NATIVE_DIAGNOSTIC_ONLY' for r in reports),'catalogue_contiguous':contiguous,'catalogue_query_covered':query_covered,'sequence_native_complete':complete and query_covered,'products':reports,'adjacent_checks':adj,'cross_cycle_dedup_certified':False,'local_pixel_coverage_verified':False,'physical_flash_density':None,'approach_speed':None,'operational':False,'ledger_eligible':False}
    report['receipt_sha256']=digest(report);return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('catalogue',type=Path);p.add_argument('directory',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    if (root/'.git').exists():
        require(all(root!=x.resolve() and root not in x.resolve().parents for x in (a.catalogue,a.directory,a.output)), 'private files must be outside repository')
    require(a.catalogue.stat().st_size<=8*1024**2,'catalogue cap')
    r=replay(a.catalogue.read_bytes(),a.directory)
    with a.output.open('x') as f:json.dump(r,f,indent=2,allow_nan=False)
    print(json.dumps({k:r[k] for k in ('decoded_cycles','catalogue_cycles','sequence_native_complete','receipt_sha256')}))
    return 0 if r['sequence_native_complete'] else 2


if __name__=='__main__':raise SystemExit(main())
