"""ALICE-05 bounded public IGN ground elevation witness; no watershed acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

BASE="https://servicios.idee.es/wcs-inspire/mdt"
COVERAGE="Elevacion25830_5"
BOUNDS=(889550,4335860,892515,4339295)
ORIGINAL_UTM31_BOUNDS=(370750,4327250,373500,4330500)
CAP=32*1024**2
DOC="https://www.idee.es/csw-codsi-idee/srv/api/records/spaignMDT05"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def get(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.netloc!="servicios.idee.es" or p.path!="/wcs-inspire/mdt":
        raise ValueError("outside approved IGN endpoint")
    with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":"MeteoPortinatx-ALICE/0.8","Accept-Encoding":"identity"}),timeout=90) as r:
        if r.status!=200 or r.headers.get("Content-Encoding","identity")!="identity":
            raise ValueError("unexpected response")
        raw=r.read(CAP+1)
        if not 0<len(raw)<=CAP:
            raise ValueError("response cap")
        return raw


def url(operation,fmt=None,axes=None):
    if operation not in ("GetCapabilities","DescribeCoverage","GetCoverage"):
        raise ValueError("unexpected operation")
    params=[("SERVICE","WCS"),("VERSION","2.0.1"),("REQUEST",operation)]
    if operation!="GetCapabilities":
        params.append(("COVERAGEID",COVERAGE))
    if operation=="GetCoverage":
        if fmt not in ("image/tiff","image/geotiff","image/tiff; application=geotiff") or axes not in (("x","y"),("X","Y"),("E","N")):
            raise ValueError("unsupported raster format or axes")
        w,s,e,n=BOUNDS
        params.extend([("FORMAT",fmt),("SUBSET",f"{axes[0]}({w},{e})"),("SUBSET",f"{axes[1]}({s},{n})")])
    return BASE+"?"+urlencode(params)


def xml(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML declarations")
    return ET.fromstring(raw)


def texts(root,tag):
    return {e.text.strip() for e in root.iter() if e.tag.split("}")[-1]==tag and e.text}


def check_description(raw):
    r=xml(raw)
    if COVERAGE not in texts(r,"CoverageId"):
        raise ValueError("coverage identity")
    envelopes=[e for e in r.iter() if e.tag.split("}")[-1]=="Envelope"]
    axes=None
    for e in envelopes:
        crs=e.get("srsName","")
        a=tuple(e.get("axisLabels","").split())
        if crs in ("http://www.opengis.net/def/crs/EPSG/0/25830","urn:ogc:def:crs:EPSG::25830","EPSG:25830") and a in (("x","y"),("X","Y"),("E","N")):
            axes=a
    if axes is None:
        raise ValueError("native CRS/axes not verified")
    vectors=[tuple(map(float,e.text.split())) for e in r.iter() if e.tag.split("}")[-1]=="offsetVector" and e.text]
    if len(vectors)!=2 or {tuple(abs(v) for v in x) for x in vectors}!={(5.,0.),(0.,5.)}:
        raise ValueError("5m native grid not verified")
    return axes


def raster(raw):
    import numpy as np
    from rasterio.io import MemoryFile
    if not raw.startswith((b"II*\x00",b"MM\x00*")):
        raise ValueError("not native TIFF")
    with MemoryFile(raw) as m,m.open() as ds:
        if ds.driver!="GTiff" or ds.count!=1 or not ds.crs or ds.crs.to_epsg()!=25830:
            raise ValueError("unexpected raster identity")
        if ds.width*ds.height>420000 or abs(ds.transform.a-5)>1e-6 or abs(ds.transform.e+5)>1e-6 or ds.transform.b or ds.transform.d:
            raise ValueError("grid or cell cap")
        if any(abs(a-b)>5.00001 for a,b in zip(ds.bounds,BOUNDS)):
            raise ValueError("extent mismatch")
        v=ds.read(1,masked=True)
        a=v.compressed()
        if not len(a) or not np.isfinite(a).all() or a.min()<-100 or a.max()>1000:
            raise ValueError("invalid heights")
        return {"shape":[ds.height,ds.width],"bounds":list(ds.bounds),"transform":list(ds.transform)[:6],
                "epsg":25830,"valid_cells":int(len(a)),"total_cells":int(v.size),"minimum":float(a.min()),"maximum":float(a.max()),
                "nodata":ds.nodata,"explicit_mask":ds.nodata is not None or any(x.name!="all_valid" for x in ds.mask_flag_enums[0]),
                "vertical_datum_verified":False,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}


def acquire(out,fetch=get):
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"alice-ign-mdt/1","state":"UNKNOWN","coverage":COVERAGE,"requested_bounds":BOUNDS,"original_utm31_bounds":ORIGINAL_UTM31_BOUNDS,
            "requests":0,"operational":False,"physical_validation":False,"documentation":DOC}
    def save(name,request):
        report["requests"]+=1
        raw=fetch(request);(out/name).write_bytes(raw)
        return raw
    try:
        cap=save("capabilities.xml",url("GetCapabilities"))
        root=xml(cap)
        if COVERAGE not in texts(root,"CoverageId"):
            raise ValueError("exact coverage unavailable")
        formats=texts(root,"formatSupported")
        fmt=next((x for x in ("image/tiff","image/geotiff","image/tiff; application=geotiff") if x in formats),None)
        if fmt is None:
            raise ValueError("TIFF not advertised")
        desc=save("description.xml",url("DescribeCoverage"))
        axes=check_description(desc)
        raw=save("mdt.response.bin",url("GetCoverage",fmt,axes))
        report["raster"]=raster(raw)
        (out/"mdt.response.bin").rename(out/"mdt.tif")
        report.update(state="NATIVE_MDT_RECEIVED_QC_PENDING",metadata_sha256={"capabilities":hashlib.sha256(cap).hexdigest(),"description":hashlib.sha256(desc).hexdigest()})
    except Exception as exc:
        report["error_type"]=type(exc).__name__
    (out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["state"],report["requests"])
    return int(report["state"]=="UNKNOWN")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    args=p.parse_args()
    if not args.execute:
        print(json.dumps({"state":"PLAN_ONLY","bounds":BOUNDS,"coverage":COVERAGE,"operational":False}))
        return 0
    return acquire(args.out)


if __name__=="__main__":
    raise SystemExit(main())
