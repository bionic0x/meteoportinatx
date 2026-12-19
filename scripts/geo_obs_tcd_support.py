"""TCD support-aware aggregation kernel; synthetic tests only, no real TCD claim."""
import math

STRATA=((0,10,"open"),(10,40,"mixed"),(40,90,"forested"),(90,101,"dense_canopy"))
# Diagnostic bins, not calibrated acceptance thresholds.
def aggregate_tcd(pixel, values, transform, source_crs, pixel_crs, valid_mask=None):
    """Intersect native TCD cells with an FSC pixel transformed into TCD CRS.

    Pixel geometry represents the full FSC pixel, not the station-clipped fragment.
    Four aligned cells are only a special case. Projection edges are approximated
    by densified segments; use native projected metre CRS, no raster resampling.
    """
    import numpy as np
    from affine import Affine
    from pyproj import CRS, Transformer
    from shapely import segmentize
    from shapely.geometry import box
    from shapely.ops import transform as transform_geometry
    a=np.asarray(values)
    mask=np.ones(a.shape,dtype=bool) if valid_mask is None else np.asarray(valid_mask)
    if a.ndim!=2 or a.dtype!=np.uint8 or mask.shape!=a.shape or mask.dtype!=np.bool_:
        raise ValueError("native uint8 TCD and aligned validity mask required")
    if not isinstance(transform,Affine) or transform.b!=0 or transform.d!=0 or transform.a!=10 or transform.e!=-10:
        raise ValueError("native north-up 10m grid required")
    src=CRS.from_user_input(source_crs); dst=CRS.from_user_input(pixel_crs)
    if not src.is_projected or not dst.is_projected or any(not math.isclose(x.unit_conversion_factor,1) for cr in (src,dst) for x in cr.axis_info[:2]):
        raise ValueError("metric projected CRSs required")
    if pixel.geom_type!="Polygon" or pixel.is_empty or not pixel.is_valid:
        raise ValueError("valid FSC pixel polygon required")
    if src!=dst:
        pixel=transform_geometry(Transformer.from_crs(dst,src,always_xy=True).transform,segmentize(pixel,2))
    total=float(pixel.area)
    if not math.isfinite(total) or total<=0:
        raise ValueError("invalid transformed area")
    inv=~transform
    x0,y0,x1,y1=pixel.bounds
    corners=[inv*(x,y) for x in (x0,x1) for y in (y0,y1)]
    c0=max(0,math.floor(min(c for c,r in corners)));c1=min(a.shape[1],math.ceil(max(c for c,r in corners)))
    r0=max(0,math.floor(min(r for c,r in corners)));r1=min(a.shape[0],math.ceil(max(r for c,r in corners)))
    if max(0,c1-c0)*max(0,r1-r0)>100:
        raise ValueError("TCD cell budget per FSC pixel")
    samples=[]; covered=0.
    for r in range(r0,r1):
        for c in range(c0,c1):
            left,top=transform*(c,r)
            w=float(pixel.intersection(box(left,top-10,left+10,top)).area)
            if w<=0:
                continue
            covered+=w
            code=int(a[r,c])
            if mask[r,c] and 0<=code<=100:
                samples.append((code,w))
    area=sum(w for _,w in samples)
    if covered>total*(1+1e-8) or area>covered+1e-8:
        raise ValueError("area mismatch")
    result={"tcd_valid_fraction_pct":min(100.,100*area/total),"tcd_covered_fraction_pct":min(100.,100*covered/total),
            "tcd_mean_pct":None,"tcd_std_pct":None,"tcd_range_pp":None,"tcd_min_pct":None,"tcd_max_pct":None,
            "tcd_stratum":"UNKNOWN","heterogeneity_class":"UNKNOWN",
            "tcd_contributing_cells":len(samples)}
    if not samples or not math.isclose(area,total,rel_tol=1e-6,abs_tol=1e-6):
        return result
    mean=sum(v*w for v,w in samples)/area
    std=math.sqrt(sum(w*(v-mean)**2 for v,w in samples)/area)
    lo=min(v for v,_ in samples);hi=max(v for v,_ in samples)
    result.update(tcd_mean_pct=mean,tcd_std_pct=std,tcd_range_pp=hi-lo,tcd_min_pct=lo,tcd_max_pct=hi,
                  tcd_stratum=next(s for l,h,s in STRATA if l<=mean<h),
                  heterogeneity_class="HIGH_RANGE" if hi-lo>=40 else "LOW_RANGE")
    return result

def self_test():
    import numpy as np
    from affine import Affine
    from shapely.geometry import box
    t=Affine(10,0,500000,0,-10,4700000)
    pixel=box(500000,4699980,500020,4700000)
    a=np.array([[0,80],[0,80]],dtype=np.uint8)
    b=np.full((2,2),40,dtype=np.uint8)
    def f(values,geom=pixel):
        return aggregate_tcd(geom,values,t,"EPSG:32631","EPSG:32631")
    r=f(a);s=f(b)
    assert r["tcd_mean_pct"]==s["tcd_mean_pct"]==40
    assert r["tcd_std_pct"]==40 and r["tcd_range_pp"]==80 and s["tcd_std_pct"]==0
    assert r["heterogeneity_class"]=="HIGH_RANGE" and s["heterogeneity_class"]=="LOW_RANGE"
    assert f(np.array([[0,255],[0,80]],dtype=np.uint8))["tcd_mean_pct"] is None
    off=box(500005,4699985,500015,4699995)
    assert f(a,off)["tcd_mean_pct"]==40
    # Shifted 20m pixel overlaps nine 10m cells with fractional weights.
    shifted=box(500005,4699975,500025,4699995)
    grid=np.array([[0,0,100],[0,0,100],[0,0,100]],dtype=np.uint8)
    q=f(grid,shifted)
    assert q["tcd_contributing_cells"]==9 and abs(q["tcd_mean_pct"]-25)<1e-9
    from pyproj import Transformer
    from shapely.ops import transform as tr
    src=tr(Transformer.from_crs(32631,3035,always_xy=True).transform,pixel)
    from shapely import segmentize
    # Cross-CRS round trip, native values homogeneous.
    x=aggregate_tcd(segmentize(src,2),np.full((4,4),40,dtype=np.uint8),Affine(10,0,499990,0,-10,4700010),"EPSG:32631","EPSG:3035")
    assert x["tcd_mean_pct"]==40 or (x["tcd_mean_pct"] is not None and abs(x["tcd_mean_pct"]-40)<1e-8)
    print("TCD synthetic overlap, heterogeneity, nodata and CRS tests PASS")
if __name__=="__main__":
    self_test()
