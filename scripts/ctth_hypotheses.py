"""Research-only CTTH association: retain all positions; never choose a correction."""
import math
import re
from datetime import datetime, timedelta
from pyproj import Geod
from li_fci_geometry_shadow import Geometry

RADII=(10,20,30,50)
GEOD=Geod(ellps="WGS84")


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def scalar(text):
    require(isinstance(text,str) and re.fullmatch(r"\[\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\s*\]",text),"scalar metadata")
    n=float(text.strip()[1:-1])
    require(math.isfinite(n),"finite metadata")
    return n


def utc(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    require(dt.utcoffset()==timedelta(0),"UTC required")
    return dt


def distance(p,q):
    return abs(GEOD.inv(*p,*q)[2])/1000


def geometry(sample):
    meta=sample["meta"]
    p=meta["mtg_geos_projection"]
    require(p["grid_mapping_name"]=="b'geostationary'" and p["sweep_angle_axis"]=="b'y'" and
            scalar(p["latitude_of_projection_origin"])==0,"native projection")
    a,b,h,rf,lon=(scalar(p[k]) for k in ("semi_major_axis","semi_minor_axis","perspective_point_height","inverse_flattening","longitude_of_projection_origin"))
    # Archived L2 semi-minor axis is rounded to metres; rf is more precise.
    require(abs(a*(1-1/rf)-b)<=1,"ellipsoid consistency")
    return Geometry(dict(proj="geos",a=a,rf=rf,h=h,lon_0=lon,sweep="y",units="m"))


def hypotheses(sample):
    g=geometry(sample)
    p=tuple(map(float,sample["point"]))
    g.xy(*p)
    m=sample["meta"]
    sx,ox=(scalar(m["x"][k]) for k in ("scale_factor","add_offset"))
    sy,oy=(scalar(m["y"][k]) for k in ("scale_factor","add_offset"))
    require(sx<0<sy and abs(sx*g.h-(-2000))<30 and abs(sy*g.h-2000)<30,"native spacing")
    diagnostics=[]
    for sign in ("-1","1"):
        s=sample["samples"][sign]
        for offset in (0,1):
            i,j=s["i"],s["j"]
            require(type(i) is int and type(j) is int and 1<=i+offset<=5568 and 1<=j+offset<=5568,"sample indices")
            # Product x orientation is positive west; legacy samples tested both signs.
            q=g.to_geo.transform(-g.h*((i+offset)*sx+ox),g.h*((j+offset)*sy+oy),errcheck=True)
            diagnostics.append(dict(sample_sign=sign,index_offset=offset,position=list(q),distance_km=distance(p,q)))
    diagnostics.sort(key=lambda x:x["distance_km"])
    best=diagnostics[0]
    require(best["distance_km"]<=3 and diagnostics[1]["distance_km"]>best["distance_km"]+1,
            "ambiguous archived sample location")
    vals=sample["samples"][best["sample_sign"]]["values"]
    def centre(name):
        a=vals[name]
        require(len(a)==3 and all(len(r)==3 for r in a),"3x3 sample required")
        n=float(a[1][1])
        require(math.isfinite(n),"finite retrieval")
        return n
    height=centre("cloud_top_height")
    ctt=centre("cloud_top_temperature")
    dlon,dlat=centre("delta_longitude"),centre("delta_latitude")
    require(0<height<=20000 and 150<=ctt<=340 and abs(dlon)<=1 and abs(dlat)<=1,"retrieval ranges")
    geo=g.parallax(*p,height)
    corrected=(geo["lon"],geo["lat"])
    product=(p[0]+dlon,p[1]+dlat)
    g.xy(*product)
    max_shift=g.parallax(*p,20000)["shift_m"]/1000
    product_shift=distance(p,product)
    # Conservative scalar necessary condition, not a proof of vector compatibility.
    # Allow 2 km for rounded archived coordinates and sampling uncertainty.
    compatible=product_shift<=max_shift+2
    return dict(state="HOLD",selected_correction=None,apparent=list(p),
                ctth_height_geometry=list(corrected),product_delta=list(product),
                geometry_shift_km=distance(p,corrected),product_shift_km=product_shift,
                max_geometric_shift_at_20km_km=max_shift,
                product_delta_within_height_bound=compatible,
                product_delta_check="WITHIN_SCALAR_BOUND_UNVERIFIED" if compatible else "EXCEEDS_SCALAR_BOUND",
                product_delta_bound_tolerance_km=2,
                disagreement_km=distance(corrected,product),height_m=height,ctt_k=ctt,
                quality_status=centre("quality_status"),quality_method=centre("quality_method"),
                sampling_candidates=diagnostics,closest_archived_sample=best,
                native_retrieval_verified=False,operational=False)


def associate(h,events,start,end,transport_complete):
    require(end-start==timedelta(minutes=10) and start.utcoffset()==end.utcoffset()==timedelta(0),"exact UTC slot")
    require(type(transport_complete) is bool,"explicit transport status")
    counts={k:{str(r):0 for r in RADII} for k in ("apparent","ctth_height_geometry","product_delta")}
    seen={}
    for fid,t,lat,lon in events:
        require(type(fid) is int and all(map(math.isfinite,(t,lat,lon))) and -90<=lat<=90 and -180<=lon<=180,"record")
        if not start.timestamp()<=t<end.timestamp():
            continue
        key=(fid,t)
        if key in seen:
            require(seen[key]==(lat,lon),"conflicting record coordinates")
            continue
        seen[key]=(lat,lon)
        for k,radii in counts.items():
            d=distance(h[k],(lon,lat))
            for r in RADII:
                if d<=r:
                    radii[str(r)]+=1
    return dict(h,raw_received_centres=counts,transport_complete=transport_complete,
                distinct_archived_record_keys=len(seen),local_exposure_verified=False,
                physical_flash_deduplication_verified=False,lightning_jump=None,
                physical_flash_density=None,ledger_eligible=False)
