"""Research geometry: native geostationary surface footprint and height sensitivity.
No native exposure, cloud-height retrieval, or LI parallax correction is certified.
"""
import argparse
import json
import math
from pathlib import Path

from pyproj import CRS, Geod, Transformer


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Geometry:
    def __init__(self, projection):
        self.crs = CRS.from_user_input(projection)
        cf = self.crs.to_cf()
        require(cf.get('grid_mapping_name') == 'geostationary', 'geostationary CRS required')
        require(float(cf.get('latitude_of_projection_origin', 0)) == 0,
                'equatorial virtual satellite required')
        require(len(self.crs.axis_info) == 2 and
                all(x.unit_conversion_factor == 1 for x in self.crs.axis_info),
                'projected coordinates in metres required')
        self.a = float(cf['semi_major_axis'])
        self.b = float(cf['semi_minor_axis'])
        self.h = float(cf['perspective_point_height'])
        self.lon0 = float(cf['longitude_of_projection_origin'])
        require(all(map(math.isfinite, (self.a,self.b,self.h,self.lon0))) and
                6e6 < self.b <= self.a < 7e6 and 3e7 < self.h < 4e7,
                'unsupported Earth or satellite parameters')
        self.geod = Geod(a=self.a,b=self.b)
        self.geo = self.crs.geodetic_crs
        self.to_grid = Transformer.from_crs(self.geo,self.crs,always_xy=True)
        self.to_geo = Transformer.from_crs(self.crs,self.geo,always_xy=True)
        # Match the native ellipsoid, not a silently substituted WGS84 datum.
        geocent = CRS.from_proj4(f'+proj=geocent +a={self.a} +b={self.b} +units=m +no_defs')
        longlat = CRS.from_proj4(f'+proj=longlat +a={self.a} +b={self.b} +no_defs').to_3d()
        self.to_xyz = Transformer.from_crs(longlat,geocent,always_xy=True)
        self.from_xyz = Transformer.from_crs(geocent,longlat,always_xy=True)
        self.satellite = self.to_xyz.transform(self.lon0,0,self.h,errcheck=True)

    def xy(self,lon,lat):
        require(math.isfinite(lon) and math.isfinite(lat) and
                -180<=lon<=180 and -90<=lat<=90,'invalid coordinates')
        try:
            x,y=self.to_grid.transform(lon,lat,errcheck=True)
        except Exception as exc:
            raise ValueError('point outside native view') from exc
        require(math.isfinite(x) and math.isfinite(y),'point outside native view')
        return x,y

    def area(self,x,y,dx,dy,n=16):
        """Integrate a densified inverse-projected pixel perimeter on the ellipsoid."""
        require(all(map(math.isfinite,(x,y,dx,dy))) and 0<dx<=100000 and
                0<dy<=100000 and type(n) is int and 1<=n<=64,'invalid pixel geometry')
        corners=[(x-dx/2,y-dy/2),(x+dx/2,y-dy/2),
                 (x+dx/2,y+dy/2),(x-dx/2,y+dy/2)]
        lon=[];lat=[]
        for a,b in zip(corners,corners[1:]+corners[:1]):
            for i in range(n):
                t=i/n
                try:
                    lo,la=self.to_geo.transform(a[0]+t*(b[0]-a[0]),
                        a[1]+t*(b[1]-a[1]),errcheck=True)
                except Exception as exc:
                    raise ValueError('pixel intersects invalid projection') from exc
                require(math.isfinite(lo) and math.isfinite(la),'pixel outside visible disk')
                lon.append(lo);lat.append(la)
        area,_=self.geod.polygon_area_perimeter(lon,lat)
        require(math.isfinite(area) and abs(area)>0,'invalid footprint')
        return abs(area)

    def parallax(self,lon,lat,height_m):
        """Intersect the native viewing ray with constant geodetic height.
        Output the point vertically below the assumed-height cloud top.
        """
        self.xy(lon,lat)
        require(math.isfinite(height_m) and 0<=height_m<=25000,'invalid height')
        if height_m==0:
            return dict(lon=lon,lat=lat,assumed_height_m=0,shift_m=0.0,height_residual_m=0.0)
        ground=self.to_xyz.transform(lon,lat,0,errcheck=True)
        def at(t):
            return self.from_xyz.transform(*(a+t*(b-a) for a,b in
                zip(ground,self.satellite)),errcheck=True)
        lo=0.0;hi=1.0
        for _ in range(60):
            mid=(lo+hi)/2
            _,_,height=at(mid)
            if height<height_m:
                lo=mid
            else:
                hi=mid
        qlon,qlat,height=at((lo+hi)/2)
        require(abs(height-height_m)<=0.01,'height intersection did not converge')
        _,_,distance=self.geod.inv(lon,lat,qlon,qlat)
        return dict(lon=qlon,lat=qlat,assumed_height_m=height_m,
                    shift_m=distance,height_residual_m=height-height_m)


def diagnostic(projection,lon,lat,dx,dy,heights):
    require(0<len(heights)<=16,'height count')
    g=Geometry(projection)
    x,y=g.xy(lon,lat)
    a8=g.area(x,y,dx,dy,8);a16=g.area(x,y,dx,dy,16)
    return dict(schema='li-fci-geometry-shadow-v1',state='GEOMETRY_DIAGNOSTIC_ONLY',
        projection_wkt=g.crs.to_wkt(),nominal_point=dict(lon=lon,lat=lat),
        projected_pixel_m=[dx,dy],surface_pixel_area_m2=a16,
        perimeter_refinement_difference_m2=abs(a16-a8),
        height_scenarios=[g.parallax(lon,lat,h) for h in heights],
        native_crs_provenance_verified=False,native_grid_centre_verified=False,
        cloud_height_observed=False,local_exposure_verified=False,
        physical_flash_density=None,lightning_jump=None,
        li_parallax_applied=False,operational=False,ledger_eligible=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--projection',required=True,help='native CRS definition, not an assumed nominal grid')
    p.add_argument('--lon',type=float,required=True)
    p.add_argument('--lat',type=float,required=True)
    p.add_argument('--dx',type=float,required=True)
    p.add_argument('--dy',type=float,required=True)
    p.add_argument('--heights',type=float,nargs='+',default=[8000,12000,16000])
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    root=Path(__file__).resolve().parents[1]
    require(not (root/'.git').exists() or root not in a.out.resolve().parents,
            'private diagnostic outside repository')
    r=diagnostic(a.projection,a.lon,a.lat,a.dx,a.dy,a.heights)
    with a.out.open('x') as f:
        json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(json.dumps({k:v for k,v in r.items() if k!='projection_wkt'},indent=2))


if __name__=='__main__':main()
