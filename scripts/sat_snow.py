"""SAT-04/05, native h18v04 grids. QA-filtered, no spatial upsampling."""

import os, json, urllib.request, urllib.parse, http.client, io, re
import h5py


def download(name, day="2026-01-15"):
    q = urllib.parse.urlencode(
        dict(
            short_name=name,
            temporal=day + "T00:00:00Z," + day + "T23:59:59Z",
            point="1.9,42.5",
            page_size=5,
        )
    )
    data = json.load(
        urllib.request.urlopen(
            "https://cmr.earthdata.nasa.gov/search/granules.json?" + q, timeout=30
        )
    )["feed"]["entry"]
    host = "data.nsidc.earthdatacloud.nasa.gov"
    path = next(
        u.path
        for g in data
        for l in g["links"]
        if (u := urllib.parse.urlsplit(l["href"])).netloc == host
        and u.scheme == "https"
        and u.path.endswith(".h5" if name in ("VNP10A1", "VJ110A1") else ".hdf")
        and name in u.path
        and "h18v04" in u.path
    )
    c = http.client.HTTPSConnection(host, timeout=45)
    c.request(
        "GET",
        path,
        headers={"Authorization": "Bearer " + os.environ["EARTHDATA_TOKEN"].strip()},
    )
    r = c.getresponse()
    if r.status in (301, 302, 303, 307, 308):
        u = urllib.parse.urlsplit(r.getheader("Location"))
        if u.scheme != "https" or not re.fullmatch(
            r"(?:[a-z0-9-]+\.cloudfront\.net|(?:nsidc-cumulus-prod-protected\.)?s3[.-]us-west-2\.amazonaws\.com)",
            u.netloc,
        ):
            raise ValueError("unapproved redirect")
        c.close()
        c = http.client.HTTPSConnection(u.netloc, timeout=45)
        c.request("GET", u.path + "?" + u.query)
        r = c.getresponse()
    if r.status != 200:
        raise ValueError("download unavailable")
    raw = r.read(128 * 1024**2 + 1)
    if len(raw) > 128 * 1024**2 or not raw.startswith(
        (b"\x89HDF", b"\x0e\x03\x13\x01")
    ):
        raise ValueError("unexpected file")
    return raw, os.path.basename(path)


import datetime
import hashlib
import tempfile
import numpy as np


def crop(n):
    # Sinusoidal h18v04 spans x/R 0..10 degrees, latitude 50..40.
    i, j = np.mgrid[int(0.72 * n) : int(0.79 * n), int(0.09 * n) : int(0.18 * n)]
    lat = 50 - (i + 0.5) * 10 / n
    lon = (j + 0.5) * 10 / n / np.cos(np.deg2rad(lat))
    return (
        i.min(),
        j.min(),
        (lat >= 42.2) & (lat <= 42.7) & (lon >= 1.4) & (lon <= 2.3),
    )


def summarize(ndsi, qa, mask, albedo=None):
    valid = mask & (qa >= 0) & (qa <= 1) & (ndsi >= 0) & (ndsi <= 100)
    snow = valid & (ndsi > 0)
    out = dict(
        pixels=int(mask.sum()),
        valid=int(valid.sum()),
        snow=int(snow.sum()),
        snow_fraction=float(snow.sum() / valid.sum()) if valid.any() else None,
    )
    if albedo is not None:
        good = snow & (albedo >= 1) & (albedo <= 100)
        out.update(
            albedo_count=int(good.sum()),
            albedo_median=float(np.median(albedo[good]) / 100) if good.any() else None,
        )
    return out


def process(name, day, *, include_arrays=False):
    raw, title = download(name, day)
    viirs = name in ("VNP10A1", "VJ110A1")
    if (".002." if viirs else ".061.") not in title:
        raise ValueError("unexpected version")
    n = 3000 if viirs else 2400
    i, j, mask = crop(n)
    region = np.s_[i : i + mask.shape[0], j : j + mask.shape[1]]
    if viirs:
        with h5py.File(io.BytesIO(raw)) as f:
            g = f["HDFEOS/GRIDS/VIIRS_Grid_IMG_2D/Data Fields"]
            qa = "Basic_QA" if "Basic_QA" in g else "NDSI_Snow_Cover_Basic_QA"
            vals = [g["NDSI_Snow_Cover"][region], g[qa][region], None]
            out = summarize(vals[0], vals[1], mask)
    else:
        from pyhdf.SD import SD, SDC

        with tempfile.NamedTemporaryFile(suffix=".hdf") as tmp:
            tmp.write(raw)
            tmp.flush()
            ds = SD(tmp.name, SDC.READ)
            try:
                fields = ds.datasets()
                alb = next(
                    k
                    for k in ("Snow_Albedo_Daily_Tile", "Snow_Albedo_Daily_Tile_500m")
                    if k in fields
                )
                vals = [
                    ds.select(k).get(start=(int(i), int(j)), count=mask.shape)
                    for k in ("NDSI_Snow_Cover", "NDSI_Snow_Cover_Basic_QA", alb)
                ]
                out = summarize(vals[0], vals[1], mask, vals[2])
            finally:
                ds.end()
    result = dict(out, source=title, sha256=hashlib.sha256(raw).hexdigest(), day=day)
    if include_arrays:
        return result, vals, (int(i), int(j))
    return result


if __name__ == "__main__":
    day = datetime.date.fromisoformat(os.environ["SNOW_DAY"]).isoformat()
    result = {}
    viirs = os.environ.get("VIIRS_PRODUCT", "VNP10A1")
    if viirs not in ("VNP10A1", "VJ110A1"):
        raise SystemExit("Unknown VIIRS product")
    for name in (viirs, "MOD10A1", "MYD10A1"):
        try:
            result[name] = process(name, day)
            print("SAT", name, json.dumps(result[name]))
        except Exception as exc:
            print("snow_error", name, type(exc).__name__)
    with open("sat-snow.json", "w") as f:
        json.dump(result, f, allow_nan=False)
    if len(result) != 3:
        raise SystemExit(1)
