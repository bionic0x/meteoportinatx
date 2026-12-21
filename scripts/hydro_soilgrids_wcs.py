"""Bounded public SoilGrids WCS pilot, not calibrated hydraulic parameters."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
import xml.etree.ElementTree as ET

BASE = "https://maps.isric.org/mapserv"
CRS_URI = "http://www.opengis.net/def/crs/EPSG/0/152160"
IGH = "+proj=igh +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +no_defs"
# Native IGH envelope enclosing the existing 2x2 km EPSG:25831 ortho pilot.
AOI_UTM = (370000, 4329000, 372000, 4331000)
BOUNDS = (877000, 4352500, 880000, 4354750)
DEPTHS = ((0,5),(5,15),(15,30),(30,60),(60,100),(100,200))
# raw integer / divisor = conventional units, not hydraulic conductivity.
PROPERTIES = {"bdod":(100,"kg/dm3",250),"clay":(10,"percent_mass",1000),
              "sand":(10,"percent_mass",1000),"silt":(10,"percent_mass",1000),
              "soc":(10,"g/kg",10000),"cfvo":(10,"percent_volume",1000)}
CAP = 4*1024**2
DOC = "https://docs.isric.org/globaldata/soilgrids/wcs.html"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def get(url):
    p = urlsplit(url)
    if p.scheme != "https" or p.netloc != "maps.isric.org" or p.path != "/mapserv":
        raise ValueError("outside approved service")
    with build_opener(NoRedirect()).open(Request(url, headers={
            "User-Agent":"MeteoPortinatx-HYDRO/0.8",
            "Accept-Encoding":"identity"}), timeout=45) as r:
        if r.status != 200 or r.headers.get("Content-Encoding","identity") != "identity":
            raise ValueError("unexpected response")
        raw = r.read(CAP+1)
        if not raw or len(raw)>CAP:
            raise ValueError("response size")
        return raw


def url(prop, operation, coverage=None):
    if prop not in PROPERTIES or operation not in ("GetCapabilities","DescribeCoverage","GetCoverage"):
        raise ValueError("outside fixed contract")
    allowed = {f"{prop}_{a}-{b}cm_mean" for a,b in DEPTHS}
    params = [("map",f"/map/{prop}.map"),("SERVICE","WCS"),
              ("VERSION","2.0.1"),("REQUEST",operation)]
    if operation != "GetCapabilities":
        if coverage not in allowed:
            raise ValueError("outside approved depth/mean")
        params.append(("COVERAGEID",coverage))
    elif coverage is not None:
        raise ValueError("unexpected coverage")
    if operation == "GetCoverage":
        w,s,e,n=BOUNDS
        params.extend([("FORMAT","image/tiff"),("SUBSET",f"x({w},{e})"),
                       ("SUBSET",f"y({s},{n})"),("SUBSETTINGCRS",CRS_URI),("OUTPUTCRS",CRS_URI)])
    return BASE+"?"+urlencode(params)


def metadata_ids(raw):
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML declarations forbidden")
    root=ET.fromstring(raw)
    if root.tag.split("}")[-1] not in ("Capabilities","CoverageDescriptions"):
        raise ValueError("not a WCS metadata response")
    return {e.text.strip() for e in root.iter()
            if e.tag.split("}")[-1]=="CoverageId" and e.text}


def validate_description(raw, cov):
    if cov not in metadata_ids(raw):
        raise ValueError("coverage description identity mismatch")
    root=ET.fromstring(raw)
    envelopes=[e for e in root.iter() if e.tag.split("}")[-1]=="Envelope"]
    formats={e.text.strip() for e in root.iter() if e.tag.split("}")[-1]=="nativeFormat" and e.text}
    if not any(e.get("srsName")==CRS_URI and e.get("axisLabels")=="x y" for e in envelopes):
        raise ValueError("description CRS or axes changed")
    if "image/tiff" not in formats:
        raise ValueError("native format changed")
    vectors=[tuple(map(float,e.text.split())) for e in root.iter()
             if e.tag.split("}")[-1]=="offsetVector" and e.text]
    if vectors!=[(250.,0.),(0.,-250.)]:
        raise ValueError("native grid spacing changed")
    # RangeType uom is documented separately; retain any mismatch.
    return sorted({e.get("code") for e in root.iter()
                   if e.tag.split("}")[-1]=="uom" and e.get("code")})


def check_bounds():
    from pyproj import CRS, Transformer
    projected=Transformer.from_crs("EPSG:25831",CRS.from_proj4(IGH),always_xy=True).transform_bounds(*AOI_UTM,densify_pts=21)
    rounded=tuple((math.floor(v/250) if i<2 else math.ceil(v/250))*250 for i,v in enumerate(projected))
    if rounded != BOUNDS:
        raise ValueError("AOI changed")
    return projected


def equivalent_igh(actual):
    from pyproj import CRS, Transformer
    a=CRS.from_user_input(actual)
    b=CRS.from_proj4(IGH)
    if a.equals(b,ignore_axis_order=True):
        return True
    # Provider WKT omits zero-valued origin/offsets. Require the exact projection,
    # ellipsoid/datum, units and equivalent transforms over the full pilot extent.
    pa,pb=a.to_dict(),b.to_dict()
    for params in (pa,pb):
        for k in ("lat_0","lon_0","x_0","y_0"):
            params.setdefault(k,0)
        params.pop("type",None)
        params.pop("no_defs",None)
    if pa!=pb:
        return False
    ta=Transformer.from_crs(a,"EPSG:4326",always_xy=True)
    tb=Transformer.from_crs(b,"EPSG:4326",always_xy=True)
    w,s,e,n=BOUNDS
    return all(all(abs(x-y)<1e-8 for x,y in zip(ta.transform(i,j),tb.transform(i,j)))
               for i in (w,(w+e)/2,e) for j in (s,(s+n)/2,n))


def raster_summary(raw, prop):
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile
    if not raw.startswith((b"II*\x00",b"MM\x00*")):
        raise ValueError("not a TIFF")
    divisor,unit,upper=PROPERTIES[prop]
    with MemoryFile(raw) as mem, mem.open() as ds:
        if ds.driver!="GTiff" or ds.count!=1 or ds.width*ds.height>256 or not ds.crs:
            raise ValueError("unexpected raster contract")
        if not equivalent_igh(ds.crs):
            raise ValueError("unexpected CRS")
        if (abs(ds.transform.a-250)>1e-6 or abs(ds.transform.e+250)>1e-6
                or ds.transform.b!=0 or ds.transform.d!=0):
            raise ValueError("not native 250 m grid")
        # No upsampling or silent cropping. Accept only cell-edge differences within one native pixel.
        if any(abs(a-b)>250.0001 for a,b in zip(ds.bounds,BOUNDS)):
            raise ValueError("outside requested envelope")
        explicit_mask=ds.nodata is not None or any(f.name!="all_valid" for f in ds.mask_flag_enums[0])
        v=ds.read(1,masked=True)
        valid=~np.ma.getmaskarray(v)
        values=np.asarray(v.data)
        # A zero bulk density is physically inadmissible. Without an explicit
        # mask, retain positive values as candidates only, not verified support.
        if prop=="bdod":
            valid &= values>0
        arr=values[valid]
        if arr.size==0 or not np.isfinite(arr).all() or (arr<0).any() or (arr>upper).any():
            raise ValueError("missing or physically invalid native data")
        return {"shape":[ds.height,ds.width],"bounds":list(ds.bounds),
                "transform":list(ds.transform)[:6],"valid_cells":int(arr.size) if explicit_mask else None,
                "candidate_cells":int(arr.size),"zero_cells":int((values==0).sum()),
                "mask_status":"EXPLICIT" if explicit_mask else "UNKNOWN_PROVIDER_MASK",
                "statistics_status":"QC_CANDIDATE" if not explicit_mask else "MASKED_VALUES",
                "total_cells":int(v.size),"minimum":float(arr.min()/divisor),
                "median":float(np.median(arr)/divisor),"maximum":float(arr.max()/divisor),
                "unit":unit,"raw_divisor":divisor,
                "mask_sha256":hashlib.sha256(valid.tobytes()).hexdigest(),
                "sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}


def acquire(prop,out,fetch=get,progress=None):
    progress=progress if progress is not None else {}
    progress["stage"]="AOI"
    check_bounds()
    out.mkdir(parents=True,exist_ok=False)
    progress["stage"]="CAPABILITIES"
    caps=fetch(url(prop,"GetCapabilities"))
    (out/"capabilities.xml").write_bytes(caps)
    ids=metadata_ids(caps)
    wanted=[f"{prop}_{a}-{b}cm_mean" for a,b in DEPTHS]
    if not set(wanted)<=ids:
        raise ValueError("coverage inventory incomplete")
    formats={e.text.strip() for e in ET.fromstring(caps).iter()
             if e.tag.split("}")[-1]=="formatSupported" and e.text}
    if "image/tiff" not in formats:
        raise ValueError("TIFF not advertised")
    progress["stage"]="DESCRIPTION"
    desc=fetch(url(prop,"DescribeCoverage",wanted[0]))
    (out/"description.xml").write_bytes(desc)
    description_units=validate_description(desc,wanted[0])
    layers=[]
    for cov,(a,b) in zip(wanted,DEPTHS):
        progress.update(stage="COVERAGE_TRANSFER",coverage=cov)
        raw=fetch(url(prop,"GetCoverage",cov))
        response=out/(cov+".response.bin")
        response.write_bytes(raw)
        progress["stage"]="RASTER_QC"
        layer=raster_summary(raw,prop)
        layer.update(coverage=cov,depth_cm=[a,b])
        response.rename(out/(cov+".tif"))
        layers.append(layer)
    common_grid=len({tuple(x["transform"])+tuple(x["shape"]) for x in layers})==1
    common_mask=len({x["mask_sha256"] for x in layers})==1
    return {"schema":"soilgrids-wcs-pilot/1","state":"SIX_NATIVE_COVERAGES_RECEIVED",
            "property":prop,"aoi_utm":AOI_UTM,"native_bounds":BOUNDS,
            "layers":layers,"common_grid":common_grid,
            "common_mask":common_mask if all(x["mask_status"]=="EXPLICIT" for x in layers) else None,
            "description_uom":description_units,"unit_metadata_status":"REVIEW_REQUIRED",
            "metadata_sha256":{"capabilities":hashlib.sha256(caps).hexdigest(),
                               "description":hashlib.sha256(desc).hexdigest()},
            "hydraulic_parameters_calibrated":False,"operational":False,
            "depth_extrapolated":False,"documentation":DOC}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--property",choices=PROPERTIES,default="bdod")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    if not args.execute:
        report={"state":"PLAN_ONLY","property":args.property,
                "requests":[url(args.property,"GetCoverage",f"{args.property}_{a}-{b}cm_mean")
                            for a,b in DEPTHS],"operational":False}
        args.out.mkdir(exist_ok=False)
    else:
        progress={}
        try:
            report=acquire(args.property,args.out,progress=progress)
        except Exception as exc:
            args.out.mkdir(exist_ok=True)
            report={"state":"UNKNOWN","error_type":type(exc).__name__,"diagnostic":progress,"operational":False}
    (args.out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["state"])
    return int(report["state"]=="UNKNOWN")


if __name__=="__main__":
    raise SystemExit(main())
