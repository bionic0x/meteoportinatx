"""SOCIB exact DAP2 coordinate-only support trial; no physical field or wet mask."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import re
import struct
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import geo_obs_socib_catalogue_probe as catalogue

PIN='94d1f610b3cfc123761d15000b8c245dd6787784faebebe7e94e5a725b2f68c9'
RECEIPT='7e63b42cadd31e04435923b2c99ba348ff773ed5479f6ee29c0c9c0dcb6cfdf4'
ROOT='https://thredds.socib.es/thredds/dodsC/'
PATHS={
    'wmop':'operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2026/12/roms_wmop_surface_20261221.nc',
    'sapo':'operational_models/oceanographical/wave/model_run_aggregation/sapo_pitiuses/files/2026/12/sapo_pitiuses_swan_20261221000000.nc'}
AXES={'wmop':{'ocean_time':25,'lat_rho':539,'lon_rho':631,'lat_uv':539,'lon_uv':631},
      'sapo':{'latitude':178,'longitude':184,'time':85}}
CAP=64*1024
ATTRIBUTION='Data products from SOCIB; SAPO generated in collaboration with Puertos del Estado.'
SITE=(1.51803,39.11365)


def require(ok,reason):
    if not ok:raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=CAP,'metadata archive bounds')
    raw=path.read_bytes()
    require(sha(raw)==PIN,'metadata archive identity')
    with zipfile.ZipFile(path) as z:
        names={'receipt.json',*(k+'.'+s for k in AXES for s in ('dds','das'))}
        infos=z.infolist()
        require(len(infos)==len(names) and set(z.namelist())==names and
                all(i.file_size<=CAP for i in infos) and z.testzip() is None,'metadata ZIP inventory')
        r=json.loads(z.read('receipt.json'))
        digest=r.pop('sha256_receipt')
        require(digest==RECEIPT==sha(catalogue.canonical(r)) and r['gate']=='EXACT_METADATA_ONLY','receipt identity')
        for k in AXES:
            require(r['streams'][k]['path']==PATHS[k],'exact path')
            for suffix in ('dds','das'):
                asset=k+'.'+suffix;data=z.read(asset);m=r['streams'][k]['metadata'][suffix]
                require(m['asset']==asset and m['url']==ROOT+PATHS[k]+'.'+suffix and
                        m['bytes']==len(data) and m['sha256']==sha(data),'metadata identity')
            dds=z.read(k+'.dds').decode('ascii')
            for var,n in AXES[k].items():
                require(re.search(r'Float64\s+'+var+r'\['+var+r'\s*=\s*'+str(n)+r'\];',dds) is not None,'axis metadata')
            das=z.read(k+'.das').decode('ascii')
            expected='seconds since 1968-05-23 00:00:00 GMT' if k=='wmop' else 'hours since 1950-1-1 00:00:00'
            cal='gregorian' if k=='wmop' else 'proleptic_gregorian'
            require('String units "'+expected+'";' in das and 'String calendar "'+cal+'";' in das,'time metadata')
    return digest


def decode(raw,kind):
    require(kind in AXES and 0<len(raw)<=CAP,'response bounds')
    header,sep,data=raw.partition(b'\nData:\n')
    require(bool(sep) and len(header)<8192,'DAP2 data delimiter')
    match=re.fullmatch(r'\s*Dataset\s*\{(.*?)\}\s*(\S+);\s*',header.decode('ascii'),re.S)
    require(match is not None and match[2]==PATHS[kind],'constrained dataset identity')
    remaining=match[1]
    ordered=[]
    for item in remaining.split(';'):
        if not item.strip():continue
        m=re.fullmatch(r'\s*Float64\s+(\w+)\[\s*(\w+)\s*=\s*(\d+)\s*\]\s*',item)
        require(m is not None and m[1]==m[2] and m[1] in AXES[kind] and
                int(m[3])==AXES[kind][m[1]] and m[1] not in ordered,'only exact requested coordinate arrays')
        ordered.append(m[1])
    require(set(ordered)==set(AXES[kind]),'coordinate inventory')
    pos=0;out={}
    for var in ordered:
        n=AXES[kind][var]
        require(pos+8+8*n<=len(data),'truncated XDR')
        require(struct.unpack_from('>II',data,pos)==(n,n),'XDR duplicate count')
        values=struct.unpack_from('>'+str(n)+'d',data,pos+8)
        pos+=8+8*n
        require(all(math.isfinite(x) for x in values),'nonfinite coordinate')
        require(all(a<b for a,b in zip(values,values[1:])) or
                (var not in ('time','ocean_time') and all(a>b for a,b in zip(values,values[1:]))),'axis not monotonic')
        if var.startswith('lat'):require(all(-90<=x<=90 for x in values),'latitude range')
        if var.startswith('lon'):require(all(-180<=x<=180 for x in values),'longitude range')
        out[var]=values
    require(pos==len(data),'trailing unrequested data')
    return out


def valid_times(a,kind):
    epoch=datetime(1968,5,23,tzinfo=timezone.utc) if kind=='wmop' else datetime(1950,1,1,tzinfo=timezone.utc)
    values=a['ocean_time'] if kind=='wmop' else a['time']
    factor=1 if kind=='wmop' else 3600
    seconds=[v*factor for v in values]
    require(all(abs(s-round(s))<1e-4 and abs(s)<4e9 for s in seconds),'time precision/bounds')
    times=[epoch+timedelta(seconds=round(s)) for s in seconds]
    require(all(datetime(2026,12,17,tzinfo=timezone.utc)<=t<=datetime(2026,12,28,tzinfo=timezone.utc) for t in times),'unexpected valid times')
    require(all(a<b for a,b in zip(times,times[1:])),'duplicate time labels')
    return times


def extent(a,x,y):
    return [min(a[x]),min(a[y]),max(a[x]),max(a[y])]


def summarize(w,s):
    wt,st=valid_times(w,'wmop'),valid_times(s,'sapo')
    common=sorted(set(wt)&set(st))
    boxes={'wmop_rho':extent(w,'lon_rho','lat_rho'),'wmop_uv':extent(w,'lon_uv','lat_uv'),
           'sapo':extent(s,'longitude','latitude')}
    overlap=[max(x[0] for x in boxes.values()),max(x[1] for x in boxes.values()),
             min(x[2] for x in boxes.values()),min(x[3] for x in boxes.values())]
    exists=overlap[0]<=overlap[2] and overlap[1]<=overlap[3]
    return dict(valid_times_utc={'wmop':[t.isoformat() for t in wt],'sapo':[t.isoformat() for t in st]},
                common_valid_times_utc=[t.isoformat() for t in common],coordinate_extents=boxes,
                common_coordinate_bbox=overlap if exists else None,
                site_in_common_bbox=bool(exists and overlap[0]<=SITE[0]<=overlap[2] and overlap[1]<=SITE[1]<=overlap[3]),
                common_wet_support_verified=False,collocated_grid_verified=False,
                cmems_common_support_verified=False,provider_attested_initialization_utc=None)


def probe(metadata,out,opener=None):
    digest=source(metadata)
    out.mkdir(parents=True,exist_ok=False)
    opener=opener or urllib.request.build_opener(catalogue.NoRedirect())
    report=dict(schema='socib-coordinate-support-v1',metadata_receipt_sha256=digest,
                attribution=ATTRIBUTION,physical_field_access='NOT_ATTEMPTED',operational=False,
                ledger_eligible=False,streams={})
    decoded={}
    for k in AXES:
        url=ROOT+PATHS[k]+'.dods?'+','.join(AXES[k])
        r=dict(url=url,status='UNKNOWN')
        report['streams'][k]=r
        try:
            request=urllib.request.Request(url,headers={'User-Agent':'MeteoPortinatx coordinate research/0.1'})
            with opener.open(request,timeout=25) as response:
                r['http_status']=response.status
                require(response.status==200 and response.geturl()==url,'response identity')
                raw=response.read(CAP+1)
            r['bounded_bytes_read']=len(raw)
            decoded[k]=decode(raw,k)
            name=k+'-coordinates.dods'
            (out/name).write_bytes(raw)
            r.update(asset=name,sha256=sha(raw),bytes=len(raw),status='COORDINATES_DECODED')
        except urllib.error.HTTPError as e:r.update(http_status=e.code,reason='HTTP_ERROR')
        except (OSError,ValueError,struct.error,UnicodeError) as e:r['reason']=type(e).__name__
    report['gate']='UNKNOWN'
    if set(decoded)==set(AXES):
        try:
            report['support']=summarize(decoded['wmop'],decoded['sapo'])
            report['gate']='COORDINATE_SUPPORT_ONLY'
        except (ValueError,OverflowError) as e:report['support_reason']=type(e).__name__
    report['sha256_receipt']=sha(catalogue.canonical(report))
    (out/'receipt.json').write_bytes(catalogue.canonical(report)+b'\n')
    print(report['gate']+'; wet support, cycle initialization and physical fields unverified')
    return 0 if report['gate']=='COORDINATE_SUPPORT_ONLY' else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--metadata-zip',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    return probe(a.metadata_zip,a.out)


if __name__=='__main__':raise SystemExit(main())
