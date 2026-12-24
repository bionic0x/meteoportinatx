import datetime as dt, json, numpy as np, eumdac, pyproj
from netCDF4 import Dataset
import sat02_fci
from pathlib import Path


def sample(z, positions, diagnostics=False):
    a=z['mtg_geos_projection']
    h=float(a.perspective_point_height)
    proj=pyproj.Proj(proj='geos',lon_0=float(a.longitude_of_projection_origin),
                     a=float(a.semi_major_axis),b=float(a.semi_minor_axis),h=h,sweep=a.sweep_angle_axis)
    xs,ys=proj(*zip(*positions))
    if getattr(z['cloud_top_height'],'unit',None) not in ('metres','m'):
        raise ValueError('unknown height units')
    axes=[z[k][:] for k in ('x','y')]
    names=['cloud_top_height','cloud_top_temperature','quality_status','quality_overall_processing','quality_method','delta_longitude','delta_latitude']
    if diagnostics:
        for k in names+['x','y','delta_latitude','delta_longitude','product_quality']:
            print('OBS ATTR',k,str(z[k].__dict__).replace(chr(10),' ')[:1250])
    def at(x,y):
        i=int(np.argmin(abs(axes[1]-y/h)))
        j=int(np.argmin(abs(axes[0]-x/h)))
        if abs(axes[1][i]-y/h)>3e-5 or abs(axes[0][j]-x/h)>3e-5:
            raise ValueError('outside scan')
        out=[]
        for k in names:
            v=z[k][i,j]
            out.append(None if np.ma.is_masked(v) else round(float(v),5))
        return out
    return [[at(-x,y),at(x,y)] for x,y in zip(xs,ys)]


def run(coords):
    catalog=eumdac.DataStore(sat02_fci.oauth_token()).get_collection('EO:EUM:DAT:0681')
    frames={}
    for stamp in coords:
        end=dt.datetime.fromisoformat(stamp).astimezone(dt.timezone.utc)
        frames[stamp]=end
    scans=list(catalog.search(dtstart=min(frames.values())-dt.timedelta(minutes=8),dtend=max(frames.values())))
    first=True
    failures=0
    for stamp,end in sorted(frames.items(),key=lambda x:abs(x[1].minute-49)):
        try:
            p,=[p for p in scans if abs((p.sensing_end.replace(tzinfo=dt.timezone.utc)-end).total_seconds())<=60]
            name,=[n for n in p.entries if n.endswith('.nc') and 'CTTH' in n]
            with p.open(entry=name) as f:
                data=f.read(250000001)
            if len(data)>250000000: raise ValueError('oversize')
            with Dataset('ctth',memory=data) as z:
                rec=sample(z,coords[stamp],first)
                print('OBS CTH',stamp,name,json.dumps(rec,allow_nan=False))
                first=False
        except Exception as e:
            failures+=1
            print('OBS ERROR',stamp,type(e).__name__)
    if first or failures: raise SystemExit(1)


if __name__=='__main__':
    pairs=json.loads(Path('Pares-LI.json').read_text())
    run({k:[c['xy'] for c in v['cells']] for k,v in pairs.items()})