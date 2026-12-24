"""Independent WGS84 ray check against native CTTH offsets. Research diagnostics."""
import math
if __package__:
    from .sat_lineage import km
    from .sat03_motion import correct
else:
    from sat_lineage import km
    from sat03_motion import correct

A=6378.137
B=6356.752314245
SAT=A+35786.4
E2=1-B**2/A**2


def ray(lon,lat,height):
    """Met-12 at nominal 0 E, height above WGS84 in km."""
    if not all(map(math.isfinite,[lon,lat,height])) or not (abs(lon)<=180 and abs(lat)<90 and 0<=height<=22):
        raise ValueError('invalid coordinate')
    x,y=map(math.radians,(lon,lat))
    n=A/math.sqrt(1-E2*math.sin(y)**2)
    gx=n*math.cos(y)*math.cos(x)
    gy=n*math.cos(y)*math.sin(x)
    gz=n*(1-E2)*math.sin(y)
    if gx*(SAT-gx)/A**2-gy**2/A**2-gz**2/B**2<=0:
        raise ValueError('outside visible disk')
    lo,hi=0.,1.
    for _ in range(50):
        t=(lo+hi)/2
        u,v,w=gx+(SAT-gx)*t,gy*(1-t),gz*(1-t)
        rho=math.hypot(u,v)
        phi=math.atan2(w,rho*(1-E2))
        for _ in range(6):
            n=A/math.sqrt(1-E2*math.sin(phi)**2)
            phi=math.atan2(w+E2*n*math.sin(phi),rho)
        if rho/math.cos(phi)-n>height:
            hi=t
        else:
            lo=t
    return math.degrees(math.atan2(v,u)),math.degrees(phi)


def compare(lon,lat,h,dlon,dlat):
    exact=ray(lon,lat,h)
    native=None if dlon is None or dlat is None else km(exact,(lon+dlon,lat+dlat))
    return dict(wgs84=exact,sphere_km=km(exact,correct(lon,lat,h)),native_km=native,
                flag='missing' if native is None else ('disagreement' if native>2 else 'consistent'),
                operational=False)
