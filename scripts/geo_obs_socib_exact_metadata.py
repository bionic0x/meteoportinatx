"""Metadata-only SOCIB trial pinned to the certified 21 December catalogue.
No DODS field data, coordinate reads, latest/best substitution or cycle inference.
"""
import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import geo_obs_socib_catalogue_probe as catalogue

PIN='40d5d8727ee7bbdc6f9f6fd29596693c3da1fdd1e3937632d532ced168503893'
SOURCE={
    'wmop':('6e9f5dc8b5e115a55af10a4d44087506776242c993afcc0a58f97a15ae7b971c','20261221'),
    'sapo':('9a505a21ffa40ca6df6ebb78d44748f053f4b097beebcf2b42f976c1b76bf2c6','20261221000000'),
}
ROOT='https://thredds.socib.es/thredds/dodsC/'
CAP=1024**2
CAT_CAP=4*CAP
TIMEOUT=25


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def exact_paths(path):
    require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=CAT_CAP,'catalogue archive bounds')
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        require(len(infos)==3 and {i.filename for i in infos}=={'receipt.json','wmop.xml','sapo.xml'}
                and all(0<i.file_size<=CAT_CAP for i in infos) and z.testzip() is None,'catalogue ZIP integrity')
        doc=json.loads(z.read('receipt.json'))
        digest=doc.pop('sha256_receipt')
        require(digest==PIN==sha(catalogue.canonical(doc)) and doc['gate']=='CATALOGUE_CANDIDATES_ONLY'
                and doc['data_access']=='NOT_ATTEMPTED','catalogue receipt identity')
        paths={}
        for kind,(expected,stamp) in SOURCE.items():
            raw=z.read(kind+'.xml')
            r=doc['streams'][kind]
            require(sha(raw)==expected==r['sha256'] and len(raw)==r['bytes'],'catalogue XML identity')
            entries=catalogue.parse(raw,kind,CAT_CAP)
            require(entries==r['candidates'],'catalogue candidate parity')
            selected=[x['url_path'] for x in entries if x['filename_date_or_cycle_candidate']==stamp]
            require(len(selected)==1,'exact native candidate required')
            paths[kind]=selected[0]
    return paths


def classify(raw,suffix):
    require(0<len(raw)<=CAP,'metadata size')
    text=raw.decode('ascii')
    require(not any(c in text for c in ('\x00','\r\x00')),'nontext response')
    root='Dataset' if suffix=='dds' else 'Attributes'
    require(re.match(r'\s*'+root+r'\s*\{',text) is not None,'not requested DAP2 metadata')
    require(text.count('{')==text.count('}') and text.rstrip().endswith((';','}')),'incomplete metadata')
    # Inventory only. Attribute values and actual coordinates/times are not decoded.
    declarations=re.findall(r'\b(?:Byte|Int16|UInt16|Int32|UInt32|Float32|Float64|String|Url)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\[|;)',text)
    return dict(variable_or_attribute_names=sorted(set(declarations)),
                time_reference_terms=sorted(set(re.findall(
                    r'\b(?:time_run|forecast_reference_time|forecast_period|ocean_time|time|calendar|units|_FillValue|scale_factor|add_offset)\b',text))))


def probe(paths,out,opener=None):
    out.mkdir(parents=True,exist_ok=False)
    opener=opener or urllib.request.build_opener(catalogue.NoRedirect())
    report=dict(schema='geo-obs-socib-exact-metadata/0.1',catalogue_receipt_sha256=PIN,
                started_at_utc=catalogue.utc_now(),streams={},field_access='NOT_ATTEMPTED',
                provider_attested_initialization_utc=None,operational=False,
                ledger_eligible=False,licence_review='PENDING_PRODUCT_TERMS',portus_access=False)
    for kind in SOURCE:
        row=dict(path=paths[kind],metadata={},status='UNKNOWN')
        report['streams'][kind]=row
        for suffix in ('dds','das'):
            url=ROOT+paths[kind]+'.'+suffix
            result=dict(url=url,status='UNKNOWN')
            row['metadata'][suffix]=result
            start=time.monotonic()
            try:
                request=urllib.request.Request(url,headers={'User-Agent':'MeteoPortinatx metadata research/0.1'})
                with opener.open(request,timeout=TIMEOUT) as response:
                    result['http_status']=response.status
                    require(response.geturl()==url and response.status==200,'response identity')
                    raw=response.read(CAP+1)
                result['bounded_bytes_read']=len(raw)
                require(len(raw)<=CAP,'metadata cap')
                asset=kind+'.'+suffix
                (out/asset).write_bytes(raw)
                result.update(asset=asset,sha256=sha(raw),bytes=len(raw))
                result.update(classify(raw,suffix),status='METADATA_RECEIVED')
            except urllib.error.HTTPError as e:
                result.update(http_status=e.code,reason='HTTP_ERROR')
            except (OSError,ValueError) as e:
                result['reason']=type(e).__name__
            finally:
                result['elapsed_seconds']=round(time.monotonic()-start,6)
        if all(r['status']=='METADATA_RECEIVED' for r in row['metadata'].values()):
            row['status']='DDS_DAS_METADATA_ONLY'
    report['finished_at_utc']=catalogue.utc_now()
    report['gate']='EXACT_METADATA_ONLY' if all(r['status']=='DDS_DAS_METADATA_ONLY'
                       for r in report['streams'].values()) else 'UNKNOWN'
    report['sha256_receipt']=sha(catalogue.canonical(report))
    (out/'receipt.json').write_bytes(catalogue.canonical(report)+b'\n')
    print('SOCIB '+report['gate']+'; no field access or initialization attestation')
    return 0 if report['gate']=='EXACT_METADATA_ONLY' else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalogue-zip',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    return probe(exact_paths(a.catalogue_zip),a.out)


if __name__=='__main__':raise SystemExit(main())
