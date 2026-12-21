"""Snow detections on exact intersections of native h18v04 pixel footprints."""
import itertools
import json
from pathlib import Path
import numpy as np
if __package__:
    from .sat_snow_common import BOXES, DAYS, SENSORS, blocks
else:
    from sat_snow_common import BOXES, DAYS, SENSORS, blocks


def overlaps(n, m):
    # One common cell is 1/60 sinusoidal degree. Intersections sum to one.
    a = np.arange(n)[:, None] * m
    b = np.arange(m)[None, :] * n
    lengths = np.maximum(0, np.minimum(a+m, b+n) - np.maximum(a, b))
    return np.kron(lengths, lengths) / float((n*m)**2)


def compare(a, b, region):
    (x, q, i), (y, r, j) = a, b
    if i != j:
        raise ValueError("unregistered origins")
    valid = lambda n, qa: np.isin(qa, [0,1]) & (n >= 0) & (n <= 100)
    u, v = valid(x,q), valid(y,r)
    eligible = u[:,:,None] & v[:,None,:]
    weights = overlaps(round(np.sqrt(x.shape[1])), round(np.sqrt(y.shape[1])))
    def metrics(keep):
        w = weights * (eligible & keep[:,None,None])
        size = float(w.sum())
        row = dict(equivalent_cells=size, coverage=size/int(region.sum()) if region.any() else None)
        for t in (1, 40):
            a1, b1 = x[:,:,None]>=t, y[:,None,:]>=t
            for key, mask in (("left",a1),("right",b1),("different",a1!=b1)):
                row[key+str(t)] = float(w[np.broadcast_to(mask,w.shape)].sum()/size) if size else None
        return row
    return dict(cells=int(region.sum()), partial=metrics(region),
                complete=metrics(region & u.all(1) & v.all(1)))


def prepare(values, origin, factor):
    if any(k % factor for k in origin):
        raise ValueError("unaligned origin")
    nd, qa, _ = values
    return tuple(blocks(a,factor).reshape(-1,factor**2) for a in (nd,qa)) + (tuple(k//factor for k in origin),)


def run():
    from sat_snow import process
    path = Path("snow-results")
    path.mkdir(exist_ok=True)
    for day in DAYS:
        grids, hashes = {}, {}
        shape = None
        for sensor, factor in zip(SENSORS, (5,4,4), strict=True):
            info, vals, origin = process(sensor, day, include_arrays=True)
            hashes[sensor] = info["sha256"]
            grids[sensor] = prepare(vals, origin, factor)
            dims = tuple(n//factor for n in vals[0].shape)
            if shape is not None and shape != dims:
                raise ValueError("different coverage")
            shape = dims
        i,j = grids[SENSORS[0]][2]
        y,x = np.indices(shape)
        lat = 50-(y+i+.5)/60
        lon = (x+j+.5)/60/np.cos(np.deg2rad(lat))
        areas = {}
        for name,(w,s,e,n) in BOXES.items():
            mask = ((lon>=w)&(lon<e)&(lat>=s)&(lat<n)).ravel()
            areas[name] = {}
            for a,b in itertools.combinations(SENSORS,2):
                result = compare(grids[a], grids[b], mask)
                areas[name][a+"-"+b] = result
                print("PAIR",day,name,a,b,result["partial"]["coverage"],result["partial"]["different1"])
        (path/(day+".json")).write_text(json.dumps(dict(day=day,sha256=hashes,areas=areas), allow_nan=False))


if __name__=="__main__":
    run()
