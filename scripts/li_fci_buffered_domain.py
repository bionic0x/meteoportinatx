"""Research-only buffered Pyrenees FCI domain. Original v1 crop schema unchanged.

The larger rectangle is for association, while the original geographic box
remains the assessment core. This module does not acquire authenticated data.
"""
import numpy as np
from pyproj import CRS, Transformer
import li_fci_source as source

CORE=(1.4,42.2,2.3,42.7)
TRACK=(0.4,41.5,3.3,43.4)
MAX_PIXELS=500_000
COVERAGE=(-1.6,36.7,4.6,43.4)


def require(ok,why):
    if not ok:raise ValueError(why)


def masks(lon,lat):
    lon,lat=np.asarray(lon),np.asarray(lat)
    require(lon.ndim==2 and lon.shape==lat.shape and 0<lon.size<=MAX_PIXELS,'bounded native rectangle')
    def inside(box):
        w,s,e,n=box
        return np.isfinite(lon)&np.isfinite(lat)&(lon>=w)&(lon<=e)&(lat>=s)&(lat<=n)
    core=inside(CORE);tracking=inside(TRACK)
    require(core.any() and tracking.any() and not (core&~tracking).any(),'core support')
    return core,tracking


def from_grid(x_m,y_m,crs,ir,wv):
    x,y=np.asarray(x_m),np.asarray(y_m)
    require(x.ndim==y.ndim==1 and min(x.size,y.size)>=2 and x.size*y.size<=MAX_PIXELS,'bounded grid')
    for axis in (x,y):
        d=np.diff(axis)
        require(np.isfinite(axis).all() and (np.all(d>0) or np.all(d<0)) and
                np.allclose(d,d[0],rtol=0,atol=.001) and 1000<=abs(d[0])<=3000,'regular native axes')
    c=CRS.from_user_input(crs)
    require(c.to_cf().get('grid_mapping_name')=='geostationary','native geostationary CRS')
    require(all(a.unit_conversion_factor==1 for a in c.axis_info),'metric projected coordinates')
    lon,lat=Transformer.from_crs(c,c.geodetic_crs,always_xy=True).transform(*np.meshgrid(x,y))
    core,tracking=masks(lon,lat)
    # Reject a crop touching the intended buffered domain at its rectangular boundary.
    require(not (tracking[0].any() or tracking[-1].any() or tracking[:,0].any() or tracking[:,-1].any()),
            'buffer incomplete: require one native-pixel exterior margin')
    ir,wv=np.asarray(ir),np.asarray(wv)
    require(ir.shape==wv.shape==core.shape and ir.dtype.kind in 'fi' and wv.dtype.kind in 'fi','channel layout')
    bt_available=np.isfinite(ir)&(ir>=150)&(ir<=350)
    paired=bt_available&np.isfinite(wv)&(wv>=150)&(wv<=350)
    return dict(schema='fci-pyrenees-buffer-v1',x_m=x,y_m=y,core_mask=core,tracking_mask=tracking,
                ir105_bt_k=ir,wv63_bt_k=wv,bt_available=bt_available,
                core_pixels=int(core.sum()),tracking_pixels=int(tracking.sum()),
                core_paired_available_fraction=float(paired[core].mean()),
                tracking_paired_available_fraction=float(paired[tracking].mean()),
                native_pixel_quality_verified=False,operational=False,ledger_eligible=False)


def extract(scene):
    area=scene['ir_105'].attrs['area']
    require(area==scene['wv_63'].attrs['area'],'channel grid mismatch')
    x0,y0,x1,y1=source.bounds(area,TRACK)
    x0-=1;y0-=1;x1+=1;y1+=1
    require(0<=x0<=x1<area.width and 0<=y0<=y1<area.height and
            (x1-x0+1)*(y1-y0+1)<=MAX_PIXELS,'incomplete expanded native coverage')
    x,y=area.get_proj_vectors()
    s=(slice(y0,y1+1),slice(x0,x1+1))
    return from_grid(x[s[1]],y[s[0]],area.crs,scene['ir_105'][s].values,scene['wv_63'][s].values)


def select_entries(names,get_area):
    return source.select(names,get_area,COVERAGE)
