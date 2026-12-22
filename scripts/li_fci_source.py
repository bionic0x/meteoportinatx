"""Manual FCI pilot. Only individual FDHSI entries, no full disk download."""
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

BOXES = {"portinatx": (-1.6, 36.7, 4.6, 41.5), "pirineo": (1.4, 42.2, 2.3, 42.7)}
CHANNELS = ["ir_105", "wv_63"]


def cadence(now, li, unstable, last_activity):
    if unstable or last_activity is not None and 0 <= now-last_activity <= 3600:
        return 10
    if not li or li.get("state") != "FRESH" or not li.get("through"):
        return 10
    age = now - datetime.fromisoformat(li["through"]).timestamp()
    if not 0 <= age <= 600:
        return 10
    for name in BOXES:
        counts = li["counts"][name]["30"]
        if counts is None or counts["250"] != 0:
            return 10
    return 30


def entries(names):
    result = {}
    for name in names:
        m = re.search(r"FDHSI-.*-BODY-.*_(\d{4})[.]nc$", name)
        if m:
            i = int(m[1])
            if i in result:
                raise ValueError("Ambiguous chunk")
            result[i] = name
    if not result:
        raise ValueError("No FDHSI BODY entries")
    return [result[i] for i in sorted(result)]


def cache_scalars(handler):
    """Satpy 0.60 slices scalars with [:], which h5netcdf rejects."""
    import h5netcdf
    import xarray as xr
    for name, var in handler.file_content.items():
        if isinstance(var, h5netcdf.Variable) and var.shape == ():
            handler.cached_file_content[name] = xr.DataArray(var[()], dims=(), name=name)


def read(paths):
    import fsspec
    import hdf5plugin
    import h5py
    from satpy import Scene
    from satpy.readers.core.remote import FSFile
    if not h5py.h5z.filter_avail(hdf5plugin.FciDecomp.filter_id):
        raise RuntimeError("HDF5 FCIDECOMP filter unavailable")
    # In-memory filesystem routes Satpy through h5netcdf and h5py.
    fs = fsspec.filesystem("memory")
    files = []
    for path in paths:
        key = "/sat02/" + Path(path).name
        if not fs.exists(key):
            fs.put_file(path, key)
        files.append(FSFile(key, fs=fs))
    scene = Scene(reader="fci_l1c_nc", filenames=files)
    for handlers in scene._readers["fci_l1c_nc"].file_handlers.values():
        for handler in handlers:
            cache_scalars(handler)
    scene.load(CHANNELS, calibration="brightness_temperature", resolution=2000, pad_data=False)
    if any(scene[c].attrs.get("units") != "K" for c in CHANNELS):
        raise ValueError("Expected Kelvin")
    if scene["ir_105"].attrs["area"] != scene["wv_63"].attrs["area"]:
        raise ValueError("Channel grids differ")
    return scene


def bounds(area, box):
    left, bottom, right, top = box
    lon, lat = np.meshgrid(np.linspace(left, right, 33), np.linspace(bottom, top, 33))
    x, y = area.get_array_coordinates_from_lonlat(lon, lat)
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("Outside projection")
    return int(np.floor(x.min())), int(np.floor(y.min())), int(np.ceil(x.max())), int(np.ceil(y.max()))


def select(names, get_area, coverage_box=(-1.6, 36.7, 4.6, 42.7)):
    # The seed affects only request order. Each interval comes from the actual grid.
    first = round(0.85 * (len(names)-1))
    intervals = {}
    for i in sorted(range(len(names)), key=lambda j: abs(j-first)):
        if len(intervals) >= 8:
            break
        area = get_area(names[i])
        _, ymin, _, ymax = bounds(area, coverage_box)
        if ymax >= 0 and ymin < area.height:
            intervals[i] = (ymin, ymax, area.height)
        else:
            intervals[i] = None
        hits = [j for j in sorted(intervals) if intervals[j] is not None]
        if (hits and hits[-1]-hits[0]+1 == len(hits)
                and any(intervals[j][0] >= 0 for j in hits)
                and any(intervals[j][1] < intervals[j][2] for j in hits)):
            return [names[j] for j in hits]
    raise ValueError("Incomplete coverage within eight probes")


def stats(ir, wv):
    ir, wv = np.asarray(ir, dtype=float), np.asarray(wv, dtype=float)
    if ir.shape != wv.shape:
        raise ValueError("Shape mismatch")
    valid = np.isfinite(ir) & np.isfinite(wv) & (ir > 0) & (wv > 0)
    if not valid.any():
        raise ValueError("Missing brightness temperatures")
    return dict(valid_fraction=float(valid.mean()), min_ir_105_k=float(ir[valid].min()),
                max_btd_k=float((wv[valid]-ir[valid]).max()), cooling_k_10min=None)


def extract(scene, box):
    area = scene["ir_105"].attrs["area"]
    x0, y0, x1, y1 = bounds(area, box)
    if x0 < 0 or y0 < 0 or x1 >= area.width or y1 >= area.height:
        raise ValueError("Incomplete geographic coverage")
    region = (slice(y0, y1+1), slice(x0, x1+1))
    lon, lat = area.get_lonlats(data_slice=region)
    west, south, east, north = box
    mask = (lon >= west) & (lon <= east) & (lat >= south) & (lat <= north)
    return stats(*(scene[c][region].values[mask] for c in CHANNELS))


def process(product, directory):
    paths = {}

    def probe(name):
        target = directory / Path(name).name
        with product.open(entry=name) as src, target.open("xb") as dst:
            while block := src.read(1024**2):
                if dst.tell()+len(block) > 256*1024**2:
                    raise ValueError("Chunk too large")
                dst.write(block)
        paths[name] = str(target)
        return read([str(target)])["ir_105"].attrs["area"]

    selected = select(entries(product.entries), probe)
    scene = read([paths[n] for n in selected])
    return dict(product=str(product), through=product.sensing_end.isoformat(),
                downloaded=len(paths), selected=selected,
                regions={k: extract(scene, box) for k, box in BOXES.items()})


def oauth_token():
    from eumdac.token import Creds, OAuth2Token
    user, password = os.getenv("EUMDAC_USER"), os.getenv("EUMDAC_PW")
    if not user or not password:
        raise RuntimeError("Missing EUMDAC_USER or EUMDAC_PW")
    return OAuth2Token().set_credentials(Creds(user=user, pw=password))


def run():
    import eumdac
    token = oauth_token()
    collection = eumdac.DataStore(token).get_collection("EO:EUM:DAT:0662")
    now = datetime.now(timezone.utc)
    product = max(collection.search(dtstart=now-timedelta(hours=1), dtend=now),
                  key=lambda p: p.sensing_end)
    with tempfile.TemporaryDirectory() as tmp:
        report = process(product, Path(tmp))
    li = Path("sat01.json")
    report["recommended_minutes"] = cadence(
        now.timestamp(), json.loads(li.read_text()) if li.exists() else None,
        os.getenv("UNSTABLE") == "true", float(os.environ.get("LAST_ACTIVITY") or 0))
    Path("sat02.json").write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    run()
