"""Convert a verified native EGM2008 GLO-30 tile to ellipsoidal heights.
Tile conversion only: no certification of full SNAP scene coverage.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.windows import Window

GRID_SHA = '4191d471eefebf24091b56dbc604353cb3b8cf8cc70e448bb9ae56a272bef17a'
NODATA = -32768.0


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def convert(src, grid, dest, expected_source_sha):
    src, grid, dest = map(Path, (src, grid, dest))
    if dest.exists() or dest.with_suffix('.json').exists():
        raise FileExistsError(dest)
    if sha(src) != expected_source_sha or sha(grid) != GRID_SHA:
        raise ValueError('input SHA-256 mismatch')
    if any(c.isspace() for c in str(grid.resolve())):
        raise ValueError('use geoid path without spaces')
    tr = Transformer.from_pipeline(f'+proj=pipeline +step +proj=vgridshift +grids={grid.resolve()} +multiplier=1')
    n = 0
    low, high, max_rounding = float('inf'), -float('inf'), 0.0
    temp = dest.with_suffix('.partial.tif')
    if temp.exists():
        raise FileExistsError(temp)
    with rasterio.open(src) as ds:
        if ds.crs.to_epsg() != 4326 or ds.count != 1 or ds.transform.b or ds.transform.d:
            raise ValueError('expected one native north-up geographic band')
        profile = ds.profile.copy()
        profile.update(driver='GTiff', dtype='float32', nodata=NODATA, compress='deflate', tiled=True, blockxsize=256, blockysize=256, predictor=3)
        with rasterio.open(temp, 'w', **profile) as out:
            out.update_tags(AREA_OR_POINT=ds.tags().get('AREA_OR_POINT', 'Point'), vertical_reference='WGS84 ellipsoidal height; H_EGM2008 + N_EGM2008', source_sha256=expected_source_sha, geoid_sha256=GRID_SHA)
            for row in range(0, ds.height, 128):
                win = Window(0, row, ds.width, min(128, ds.height-row))
                z = ds.read(1, window=win, masked=True).astype('float64')
                valid = ~np.ma.getmaskarray(z) & np.isfinite(z.data)
                rr, cc = np.indices(z.shape)
                lon = ds.transform.c + (cc + .5) * ds.transform.a
                lat = ds.transform.f + (rr + row + .5) * ds.transform.e
                result = np.full(z.shape, NODATA, dtype='float32')
                if valid.any():
                    _, _, correction = tr.transform(lon[valid], lat[valid], np.zeros(valid.sum()), errcheck=True)
                    h = z.data[valid] + correction
                    if not np.all(np.isfinite(h)) or np.any(h == NODATA):
                        raise ValueError('invalid height')
                    result[valid] = h.astype('float32')
                    n += int(valid.sum())
                    low, high = min(low, float(correction.min())), max(high, float(correction.max()))
                    max_rounding = max(max_rounding, float(np.max(np.abs(result[valid] - h))))
                out.write(result, 1, window=win)
        source_grid = {'shape': list(ds.shape), 'bounds': list(ds.bounds), 'transform': list(ds.transform)}
    if not n:
        raise ValueError('no valid pixels')
    temp.rename(dest)
    receipt = {'schema': 'sar-ellipsoidal-dem-tile-v1', 'source_sha256': expected_source_sha, 'geoid_sha256': GRID_SHA, 'output_sha256': sha(dest), 'source_grid': source_grid, 'valid_cells': n, 'geoid_range_m': [low, high], 'float32_max_rounding_m': max_rounding, 'full_scene_coverage_verified': False, 'snap_replay_verified': False, 'operational': False, 'ledger_eligible': False}
    dest.with_suffix('.json').write_text(json.dumps(receipt, indent=2, allow_nan=False))
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', required=True)
    p.add_argument('--source-sha', required=True)
    p.add_argument('--geoid', required=True)
    p.add_argument('--out', required=True)
    a = p.parse_args()
    print(json.dumps(convert(a.source, a.geoid, a.out, a.source_sha), indent=2))
