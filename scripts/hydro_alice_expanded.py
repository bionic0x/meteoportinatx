"""ALICE-06 expanded public witnesses; bounded, no credential use or calibration."""
import argparse
import hashlib
import json
from pathlib import Path
import math
import time
from urllib.parse import urlencode,urlsplit
from urllib.request import build_opener,Request
import hydro_soilgrids_wcs as native

AOI=(370750,4327250,373500,4330500)
IGH_BOUNDS=(877250,4350750,881250,4354250)
SIZE=(2750,3250)
PROPS={**native.PROPERTIES,**{p:(10,"percent_volume",1000) for p in ("wv0010","wv0033","wv1500")}}
SERVICES={str(y):f"GOIB_Ortofoto_{y}_IB/MapServer" for y in (1956,1984,1989)}
SERVICES["2024"]="PNOA_2024_BAL_22_25cm/ImageServer"
IDEIB="https://ideib.caib.es/geoserveis/rest/"
SHA=lambda b:hashlib.sha256(b).hexdigest()


def soil_url(prop,op,depth=None):
    if prop not in PROPS or op not in ("GetCapabilities","DescribeCoverage","GetCoverage"):
        raise ValueError("outside fixed inventory")
    p=[("map",f"/map/{prop}.map"),("SERVICE","WCS"),("VERSION","2.0.1"),("REQUEST",op)]
    if op!="GetCapabilities":
        if depth not in native.DEPTHS:raise ValueError("depth")
        p.append(("COVERAGEID",f"{prop}_{depth[0]}-{depth[1]}cm_mean"))
    if op=="GetCoverage":
        w,s,e,n=IGH_BOUNDS
        p.extend([("FORMAT","image/tiff"),("SUBSET",f"x({w},{e})"),("SUBSET",f"y({s},{n})"),("SUBSETTINGCRS",native.CRS_URI),("OUTPUTCRS",native.CRS_URI)])
    return native.BASE+"?"+urlencode(p)


def soil(prop,out,report):
    import numpy as np
    from rasterio.io import MemoryFile
    from pyproj import CRS,Transformer
    b=Transformer.from_crs(25831,CRS.from_proj4(native.IGH),always_xy=True).transform_bounds(*AOI,densify_pts=21)
    assert tuple((math.floor(v/250) if i<2 else math.ceil(v/250))*250 for i,v in enumerate(b))==IGH_BOUNDS
    def save(name,url):
        if report["requests"]>=13:raise ValueError("request cap")
        report["requests"]+=1
        raw=native.get(url);(out/name).write_bytes(raw);time.sleep(1)
        return raw
    cap=save("capabilities.xml",soil_url(prop,"GetCapabilities"))
    wanted={f"{prop}_{a}-{b}cm_mean" for a,b in native.DEPTHS}
    if not wanted<=native.metadata_ids(cap):raise ValueError("missing inventory")
    for d in native.DEPTHS:
        cov=f"{prop}_{d[0]}-{d[1]}cm_mean"
        desc=save(cov+".xml",soil_url(prop,"DescribeCoverage",d));unit=native.validate_description(desc,cov)
        raw=save(cov+".response.bin",soil_url(prop,"GetCoverage",d))
        div,unit_conventional,upper=PROPS[prop]
        with MemoryFile(raw) as m,m.open() as ds:
            if ds.driver!="GTiff" or ds.count!=1 or not ds.crs or not native.equivalent_igh(ds.crs) or ds.width*ds.height>256:raise ValueError("raster identity")
            if ds.transform.a!=250 or ds.transform.e!=-250 or ds.transform.b or ds.transform.d or any(abs(x-y)>250.0001 for x,y in zip(ds.bounds,IGH_BOUNDS)):raise ValueError("grid")
            v=ds.read(1,masked=True);a=v.compressed()
            if prop=="bdod":a=a[a>0]
            if not len(a) or not np.isfinite(a).all() or a.min()<0 or a.max()>upper:raise ValueError("range")
            report["layers"].append({"coverage":cov,"sha256":SHA(raw),"bytes":len(raw),"metadata_sha256":SHA(desc),"metadata_uom":unit,"unit":unit_conventional,"raw_divisor":div,"shape":list(ds.shape),"bounds":list(ds.bounds),"transform":list(ds.transform)[:6],"mask_explicit":ds.nodata is not None or any(x.name!="all_valid" for x in ds.mask_flag_enums[0]),"candidate_cells":int(len(a))})
        (out/(cov+".response.bin")).rename(out/(cov+".tif"))
    if len({tuple(x["transform"])+tuple(x["shape"]) for x in report["layers"]})!=1:raise ValueError("grid mismatch")
    report["state"]="EXPANDED_MEAN_COVERAGES_RECEIVED_QC_PENDING"


def ortho_url(year):
    if year not in SERVICES:raise ValueError("epoch")
    p={"bbox":",".join(map(str,AOI)),"bboxSR":"25831","imageSR":"25831","size":",".join(map(str,SIZE)),"format":"png32","f":"json","transparent":"true"}
    if year=="2024":op="exportImage"
    else:op="export";p["layers"]="show:0"
    return IDEIB+"services/imatges/"+SERVICES[year]+"/"+op+"?"+urlencode(p)


def ideib_get(url,generated=False):
    p=urlsplit(url)
    prefix="/geoserveis/rest/directories/arcgisoutput/imatges/" if generated else "/geoserveis/rest/services/imatges/"
    if p.scheme!="https" or p.netloc!="ideib.caib.es" or not p.path.startswith(prefix) or ".." in p.path or p.fragment:raise ValueError("endpoint")
    cap=32*1024**2 if generated else 1024**2
    with build_opener(native.NoRedirect()).open(Request(url,headers={"User-Agent":"MeteoPortinatx-ALICE/0.8","Accept-Encoding":"identity"}),timeout=90) as r:
        if r.status!=200 or r.headers.get("Content-Encoding","identity")!="identity":raise ValueError("response")
        raw=r.read(cap+1)
        if not 0<len(raw)<=cap:raise ValueError("cap")
        return raw


def ortho(year,out,report):
    import numpy as np
    from rasterio.io import MemoryFile
    report["requests"]+=1
    meta=ideib_get(ortho_url(year));(out/"export.json").write_bytes(meta);v=json.loads(meta);e=v["extent"]
    if (v["width"],v["height"])!=SIZE or any(abs(e[k]-x)>1e-6 for k,x in zip(("xmin","ymin","xmax","ymax"),AOI)) or e["spatialReference"]["wkid"]!=25831:raise ValueError("wrong grid")
    href=v["href"]
    service_prefix=SERVICES[year].replace("/","_")
    if service_prefix not in urlsplit(href).path:raise ValueError("wrong export identity")
    report["requests"]+=1;raw=ideib_get(href,True)
    (out/"export.png").write_bytes(raw)
    with MemoryFile(raw) as m,m.open() as ds:
        if ds.driver!="PNG" or (ds.width,ds.height)!=SIZE or ds.count not in (1,2,3,4):raise ValueError("not exact PNG")
        arr=ds.read();mask=ds.dataset_mask()>0
        if not mask.any() or np.ptp(arr[0][mask])==0:raise ValueError("empty export")
        report["image"]={"bytes":len(raw),"sha256":SHA(raw),"metadata_sha256":SHA(meta),"shape":list(ds.shape),"bands":ds.count,"nontransparent_fraction":float(mask.mean())}
    report["state"]="DERIVED_SERVICE_EXPORT_RECEIVED_DATE_UNVERIFIED"


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--target",required=True,choices=[*PROPS,*SERVICES]);p.add_argument("--out",type=Path,required=True);p.add_argument("--execute",action="store_true");a=p.parse_args()
    if not a.execute:
        print(json.dumps({"state":"PLAN_ONLY","aoi":AOI,"target":a.target,"operational":False}));return 0
    a.out.mkdir(parents=True,exist_ok=False)
    report={"schema":"alice-expanded-witness/1","target":a.target,"aoi_utm31":AOI,"state":"UNKNOWN","requests":0,"layers":[],"operational":False,"physical_validation":False,"ledger_eligible":False}
    try:
        if a.target in PROPS:soil(a.target,a.out,report)
        else:ortho(a.target,a.out,report)
    except Exception as exc:report["error_type"]=type(exc).__name__
    (a.out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n");print(report["state"],report["requests"]);return int(report["state"]=="UNKNOWN")


if __name__=="__main__":raise SystemExit(main())
