"""Synthetic-only spatial overlap pilot. No production decoder or A1 integration."""
import hashlib
import json
import math
from collections import defaultdict

# Documentation candidates only; not verified against December 2026 native TIFF bytes.
CODEBOOK_STATUS = "PROVISIONAL_PENDING_E1B"
PROVISIONAL_HRWSI_CODES = {
    "FSCOG": {205:"cloud_shadow",210:"water",255:"nodata"},
    "FSCTOC": {205:"cloud_shadow",210:"water",255:"nodata"},
    "GF": {205:"cloud_shadow",210:"water",255:"nodata"},
    "WSM": {110:"wet",125:"nonwet_unresolved",200:"radar_geometry",210:"water",
            220:"forest",230:"urban",240:"nonmountain",255:"nodata"},
    "SSC": {110:"wet",115:"dry",120:"snowfree_or_patchy",200:"radar_geometry",
            205:"cloud_shadow",210:"water",220:"forest",230:"urban",255:"nodata"},
}
CONTINUOUS = {"FSCOG","FSCTOC","GF"}
VALID_CLASSES = {"wet","dry","nonwet_unresolved","snowfree_or_patchy"}
MAX_CELLS = 250000

def decode_candidate(layer, code):
    if layer not in PROVISIONAL_HRWSI_CODES:
        raise ValueError("unrecognised layer")
    if layer in CONTINUOUS and 0<=code<=100:
        return "fraction"
    return PROVISIONAL_HRWSI_CODES[layer].get(code,"unknown_code")

def weighted_quantile(values, q):
    if not values:
        return None
    target=sum(w for _,w in values)*q
    acc=0.0
    for v,w in sorted(values):
        acc+=w
        if acc>=target:
            return float(v)
    return float(max(v for v,_ in values))

def extract_synthetic(values, transform, raster_crs, geometry, geometry_crs, *,
                      layer, qc_valid, fixture_id, age_hours=None, regime="unknown"):
    """Projected metre-grid polygon overlap using native pixel footprints.

    qc_valid is an explicit boolean fixture mask, NOT a decoded QAFLAGS band.
    age_hours is predecoded synthetic age relative to a hypothetical target,
    NOT native AT. No resampling, no real data claims, no observation export.
    """
    import numpy as np
    from pyproj import CRS
    from shapely.geometry import Polygon
    from affine import Affine

    if not isinstance(fixture_id,str) or not fixture_id.startswith("synthetic:"):
        raise ValueError("synthetic fixture ID required")
    if layer not in PROVISIONAL_HRWSI_CODES or regime not in ("active","stable","unknown"):
        raise ValueError("unknown layer or regime")
    crs=CRS.from_user_input(raster_crs)
    if crs!=CRS.from_user_input(geometry_crs) or not crs.is_projected or len(crs.axis_info)<2 or any(
        not math.isclose(a.unit_conversion_factor,1.0,rel_tol=0,abs_tol=1e-12) for a in crs.axis_info[:2]):
        raise ValueError("matching projected metre CRS required; no implicit reprojection")
    if not isinstance(transform,Affine) or not all(math.isfinite(x) for x in transform[:6]) or transform.determinant==0:
        raise ValueError("noninvertible or invalid affine grid")
    if geometry.geom_type not in ("Polygon","MultiPolygon") or not geometry.is_valid or geometry.is_empty:
        raise ValueError("valid nonempty polygon required")
    total=float(geometry.area)
    if not math.isfinite(total) or total<=0:
        raise ValueError("invalid polygon area")
    a=np.asarray(values); mask=np.asarray(qc_valid)
    if a.ndim!=2 or not a.size or not np.issubdtype(a.dtype,np.integer) or mask.shape!=a.shape or mask.dtype!=np.bool_:
        raise ValueError("integer 2D fixture and explicit aligned boolean QC mask required")
    if layer=="GF":
        age=np.asarray(age_hours,dtype=float)
        if age.shape!=a.shape:
            raise ValueError("GF requires aligned predecoded synthetic ages")
    elif age_hours is not None:
        raise ValueError("age matrix only for GF")
    else:
        age=None
    inv=~transform
    x0,y0,x1,y1=geometry.bounds
    corners=[inv*(x,y) for x in (x0,x1) for y in (y0,y1)]
    c0=max(0,math.floor(min(x for x,_ in corners)))
    c1=min(a.shape[1],math.ceil(max(x for x,_ in corners)))
    r0=max(0,math.floor(min(y for _,y in corners)))
    r1=min(a.shape[0],math.ceil(max(y for _,y in corners)))
    if max(0,c1-c0)*max(0,r1-r0)>MAX_CELLS:
        raise ValueError("synthetic cell budget exceeded")
    raw=defaultdict(float); excluded=defaultdict(float); classes=defaultdict(float)
    eligible=[]; ages=[]; covered=0.0; valid=0.0
    for r in range(r0,r1):
        for c in range(c0,c1):
            cell=Polygon([transform*(c,r),transform*(c+1,r),transform*(c+1,r+1),transform*(c,r+1)])
            w=float(geometry.intersection(cell).area)
            if w<=0:
                continue
            covered+=w
            code=int(a[r,c]); raw[str(code)]+=w
            kind=decode_candidate(layer,code)
            if kind!="fraction" and kind not in VALID_CLASSES:
                excluded[kind]+=w
                continue
            if not mask[r,c]:
                excluded["qa_rejected"]+=w
                continue
            if age is not None:
                h=float(age[r,c])
                if not math.isfinite(h) or h<0:
                    excluded["unknown_or_future_age"]+=w
                    continue
                if h>48:
                    excluded["stale_age"]+=w
                    continue
                ages.append((h,w))
            valid+=w
            if kind=="fraction":
                eligible.append((code,w))
            else:
                classes[kind]+=w
    tol=max(1e-7,total*1e-10)
    if covered>total+tol or not math.isclose(valid+sum(excluded.values()),covered,rel_tol=0,abs_tol=tol):
        raise ValueError("area accounting mismatch")
    outside=max(0.0,total-covered)
    pct=100*valid/total
    wet=classes.get("wet",0.0) if layer in ("WSM","SSC") and valid>0 else None
    dry=classes.get("dry",0.0) if layer=="SSC" and valid>0 else None
    pack=wet+dry if wet is not None and dry is not None else None
    age_p90=weighted_quantile(ages,.9)
    at_values=[(-h,w) for h,w in ages]
    spread=weighted_quantile(at_values,.9)-weighted_quantile(at_values,.1) if ages else None
    receipt={
        "receipt_schema":"geo-obs-e2-synthetic/0.1",
        "observation_class":"synthetic_test","is_synthetic":True,
        "ledger_eligible":False,"qc_flag":"UNKNOWN",
        "fixture_id":fixture_id,"layer":layer,"codebook_status":CODEBOOK_STATUS,
        "crs":crs.to_string(),"area_method":"exact_planar_pixel_polygon_overlap_m2",
        "total_area_m2":total,"valid_area_m2":valid,"valid_coverage_pct":pct,
        "outside_grid_area_m2":outside,"excluded_area_m2":dict(sorted(excluded.items())),
        "forest_masked_pct":100*excluded.get("forest",0)/total if layer in ("WSM","SSC") else None,
        "nonmountain_masked_pct":100*excluded.get("nonmountain",0)/total if layer=="WSM" else None,
        "radar_geometry_masked_pct":100*excluded.get("radar_geometry",0)/total if layer in ("WSM","SSC") else None,
        "unknown_code_pct":100*excluded.get("unknown_code",0)/total,
        "raw_code_area_m2":dict(sorted(raw.items())),"valid_class_area_m2":dict(sorted(classes.items())),
        "value_mean":sum(v*w for v,w in eligible)/valid if eligible and valid else None,
        "value_median":weighted_quantile(eligible,.5),
        "wet_snow_area_m2":wet,"detected_dry_snow_area_m2":dry,
        "wet_snow_over_sector_pct":100*wet/valid if wet is not None and valid else None,
        "wet_snow_over_snowpack_pct":100*wet/pack if pack else None,
        "source_age_h":sum(h*w for h,w in ages)/valid if ages and valid else None,
        "source_age_p90_h":age_p90,
        "source_age_max_h":max(h for h,_ in ages) if ages else None,
        "at_spread_h":spread,"surface_regime":regime,
        "coverage_diagnostic":"COVERAGE_OK" if pct>=50 else "LOW_COVERAGE",
        "temporal_diagnostic":"TEMPORALLY_HETEROGENEOUS" if spread is not None and spread>24 and regime in ("active","unknown") else "NOT_FLAGGED" if ages else "NOT_APPLICABLE",
    }
    receipt["sha256_receipt"]=hashlib.sha256(json.dumps(receipt,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return receipt
