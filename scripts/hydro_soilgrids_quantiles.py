"""ALICE bounded native SoilGrids means and marginal quantiles; no calibration."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import hydro_soilgrids_wcs as native

STATS = ("mean", "Q0.05", "Q0.5", "Q0.95")


def coverage_url(prop, operation, depth, stat):
    if stat not in STATS or depth not in native.DEPTHS:
        raise ValueError("outside native property statistics")
    a,b=depth
    mean=f"{prop}_{a}-{b}cm_mean"
    u=urlsplit(native.url(prop,operation,mean))
    pairs=[(k, f"{prop}_{a}-{b}cm_{stat}" if k=="COVERAGEID" else v)
           for k,v in parse_qsl(u.query)]
    return urlunsplit((u.scheme,u.netloc,u.path,urlencode(pairs),""))


def ordered(low, middle, high, mask):
    import numpy as np
    if not (low.shape==middle.shape==high.shape==mask.shape):
        raise ValueError("grid mismatch")
    valid=mask & np.isfinite(low) & np.isfinite(middle) & np.isfinite(high)
    return int(valid.sum()),int((valid & ((low>middle)|(middle>high))).sum())


def acquire(prop, out, fetch=native.get):
    from rasterio.io import MemoryFile
    import numpy as np
    native.check_bounds()
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":"alice-soilgrids-quantiles/1","property":prop,"state":"UNKNOWN",
            "operational":False,"physical_validation":False,"hydraulic_parameters_calibrated":False,
            "layers":[],"quantile_checks":[],"requests":0}
    def save(name,url):
        if report["requests"]>=49:
            raise ValueError("request cap")
        report["requests"]+=1
        raw=fetch(url)
        (out/name).write_bytes(raw)
        time.sleep(1)
        return raw
    try:
        cap=save("capabilities.xml",native.url(prop,"GetCapabilities"))
        ids=native.metadata_ids(cap)
        needed={f"{prop}_{a}-{b}cm_{stat}" for a,b in native.DEPTHS for stat in STATS}
        if not needed<=ids:
            raise ValueError("quantile inventory unavailable")
        for a,b in native.DEPTHS:
            arrays={}; masks={}; geometry={}
            for stat in STATS:
                cov=f"{prop}_{a}-{b}cm_{stat}"
                desc=save(cov+".xml",coverage_url(prop,"DescribeCoverage",(a,b),stat))
                units=native.validate_description(desc,cov)
                raw=save(cov+".tif",coverage_url(prop,"GetCoverage",(a,b),stat))
                qc=native.raster_summary(raw,prop)
                qc.update(coverage=cov,depth_cm=[a,b],statistic=stat,
                          description_uom=units,description_sha256=hashlib.sha256(desc).hexdigest())
                report["layers"].append(qc)
                with MemoryFile(raw) as m,m.open() as ds:
                    v=ds.read(1,masked=True)
                    arrays[stat]=np.asarray(v.data)
                    masks[stat]=~np.ma.getmaskarray(v)
                    geometry[stat]=(ds.shape,tuple(ds.transform),ds.crs.to_wkt())
            if len(set(geometry.values()))!=1:
                raise ValueError("native quantile geometry mismatch")
            common=np.logical_and.reduce([masks[q] for q in STATS])
            if prop=="bdod":
                common &= np.logical_and.reduce([arrays[q]>0 for q in STATS])
            n,bad=ordered(arrays["Q0.05"],arrays["Q0.5"],arrays["Q0.95"],common)
            explicit=all(x["mask_status"]=="EXPLICIT" for x in report["layers"][-4:])
            report["quantile_checks"].append({"depth_cm":[a,b],"candidate_common":n,
                 "order_conflicts":bad,"mask_status":"EXPLICIT" if explicit else "UNKNOWN_PROVIDER_MASK"})
        report["state"]="NATIVE_STATISTICS_RECEIVED_QC_PENDING"
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["stage"]="BOUNDED_NATIVE_ACQUISITION"
    (out/"receipt.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    print(report["state"],prop,report["requests"],len(report["layers"]))
    return int(report["state"]=="UNKNOWN")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--property",required=True,choices=native.PROPERTIES)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--execute",action="store_true")
    args=p.parse_args()
    if not args.execute:
        print(json.dumps({"state":"PLAN_ONLY","property":args.property,"coverage_count":24,
                          "request_cap":49,"operational":False}))
        return 0
    return acquire(args.property,args.out)


if __name__=="__main__":
    raise SystemExit(main())
