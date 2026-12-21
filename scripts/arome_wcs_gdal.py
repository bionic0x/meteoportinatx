"""Strict opt-in GDAL GRIB2 reader with independent simple-packing check.

Only the observed AROME regular-LL, instantaneous, simple-packed, unmasked
roster is supported. ecCodes remains the default adapter; no silent fallback.
"""
import math
import struct
from datetime import datetime, timedelta, timezone

PARAMS = {"t2": (0, 0, "[K]"), "tw2": (0, 27, "[K]"),
          "rh2": (1, 1, "[%]"), "wind": (2, 1, "[m/s]")}
MAX_BYTES = 16 * 1024**2
MAX_CELLS = 1_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unsigned(raw):
    return int.from_bytes(raw, "big")


def signed(raw):
    # GRIB2 uses sign-magnitude rather than two's complement.
    n = unsigned(raw)
    mask = 1 << (8 * len(raw) - 1)
    return -(n & (mask - 1)) if n & mask else n


def sections(raw):
    require(20 <= len(raw) <= MAX_BYTES and raw[:4] == b"GRIB" and
            raw[6:8] == b"\x00\x02" and unsigned(raw[8:16]) == len(raw) and
            raw[-4:] == b"7777", "single GRIB2 meteorological message")
    pos, out = 16, {}
    while pos < len(raw)-4:
        length = unsigned(raw[pos:pos+4])
        require(5 <= length <= len(raw)-4-pos, "invalid section length")
        kind = raw[pos+4]
        require(kind not in out, "duplicate section")
        out[kind] = raw[pos:pos+length]
        pos += length
    require(pos == len(raw)-4 and tuple(out) == (1,3,4,5,6,7), "unsupported GRIB layout")
    require(tuple(len(out[k]) for k in (1,3,4,5,6)) == (21,72,34,21,6), "unsupported template")
    return out


def header(raw, grid, field, height, lead, cycle, bbox):
    require(grid in ("001","0025") and field in PARAMS and type(lead) is int and
            0 <= lead <= 6, "unsupported roster")
    require(height in ((2,75) if field=="tw2" else (10,) if field=="wind" else (2,)),
            "height roster")
    s = sections(raw)
    a,g,p,d,b = (s[k] for k in (1,3,4,5,6))
    t = datetime.fromisoformat(cycle.replace("Z","+00:00"))
    require(t.utcoffset() == timedelta(0), "reference UTC")
    require(unsigned(a[5:7])==85 and a[11]==1 and a[19:21]==b"\x00\x01" and
            datetime(unsigned(a[12:14]),*a[14:19],tzinfo=timezone.utc)==t, "centre/reference")
    cat,num,unit = PARAMS[field]
    require(unsigned(p[7:9])==0 and (p[9],p[10],p[13],p[17],p[22],p[23],p[28])==
            (cat,num,204,1,103,0,255) and unsigned(p[18:22])==lead and
            unsigned(p[24:28])==height, "parameter/process/lead/level")
    nx,ny = unsigned(g[30:34]),unsigned(g[34:38])
    count = nx*ny
    step = .01 if grid=="001" else .025
    require(g[5]==0 and unsigned(g[12:14])==0 and g[14]==6 and g[71]==0 and
            unsigned(g[38:42])==0 and unsigned(g[42:46])==0xffffffff and
            0<count<=MAX_CELLS and unsigned(g[6:10])==count and
            abs(unsigned(g[63:67])/1e6-step)<1e-8 and
            abs(unsigned(g[67:71])/1e6-step)<1e-8, "grid template/spacing")
    north,west,south,east = (signed(g[i:i+4])/1e6 for i in (46,50,55,59))
    require(abs((east-west)-(nx-1)*step)<1e-7 and
            abs((north-south)-(ny-1)*step)<1e-7 and
            bbox[0]-1e-7<=west<=east<=bbox[2]+1e-7 and
            bbox[1]-1e-7<=south<=north<=bbox[3]+1e-7, "native grid extent")
    require(unsigned(d[5:9])==count and unsigned(d[9:11])==0 and b[5]==255 and
            d[20]==0 and 0<=d[19]<=32, "unsupported packing/bitmap")
    ref = struct.unpack(">f", d[11:15])[0]
    e,dec,bits = signed(d[15:17]),signed(d[17:19]),d[19]
    require(math.isfinite(ref) and -60<=e<=60 and -10<=dec<=10 and
            len(s[7][5:])==(count*bits+7)//8, "packing bounds")
    return dict(nx=nx,ny=ny,count=count,step=step,west=west,north=north,
                reference=t,valid=t+timedelta(hours=lead),unit=unit,
                height=height,lead=lead,ref=ref,binary=e,decimal=dec,bits=bits,packed=s[7][5:])


def unpack(h):
    import numpy as np
    if h["bits"]==0:
        codes=np.zeros(h["count"],dtype=np.float64)
    else:
        bits=np.unpackbits(np.frombuffer(h["packed"],dtype=np.uint8))
        used=h["count"]*h["bits"]
        require(not bits[used:].any(), "nonzero packing padding")
        codes=bits[:used].reshape(h["count"],h["bits"]).dot(
            2**np.arange(h["bits"]-1,-1,-1,dtype=np.int64))
    return (h["ref"]+codes*2.0**h["binary"])*10.0**(-h["decimal"])


def decode(raw,grid,field,height,lead,cycle,bbox):
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile
    h=header(raw,grid,field,height,lead,cycle,bbox)
    expected=unpack(h)
    with rasterio.Env(GRIB_NORMALIZE_UNITS="NO"):
        with MemoryFile(raw) as f, f.open() as ds:
            require(ds.driver=="GRIB" and ds.count==1 and ds.shape==(h["ny"],h["nx"]) and
                    ds.crs is not None and ds.crs.is_geographic and ds.nodata is None,
                    "GDAL grid identity")
            tags=ds.tags(1)
            require(tags.get("GRIB_UNIT")==h["unit"] and
                    tags.get("GRIB_SHORT_NAME")==str(height)+"-HTGL" and
                    int(tags["GRIB_REF_TIME"])==int(h["reference"].timestamp()) and
                    int(tags["GRIB_VALID_TIME"])==int(h["valid"].timestamp()) and
                    int(tags["GRIB_FORECAST_SECONDS"])==lead*3600, "GDAL metadata mismatch")
            tr=ds.transform
            require(abs(tr.a-h["step"])<1e-8 and abs(tr.e+h["step"])<1e-8 and
                    abs(tr.b)<1e-12 and abs(tr.d)<1e-12 and
                    abs(tr.c+tr.a/2-h["west"])<1e-7 and
                    abs(tr.f+tr.e/2-h["north"])<1e-7, "GDAL coordinate orientation")
            values=ds.read(1).ravel().astype(np.float64)
            require(np.isfinite(values).all() and (ds.read_masks(1)==255).all(), "invalid GDAL cells")
    error=float(np.max(np.abs(values-expected)))
    # GDAL may round a value to float32. Reject anything larger than its
    # representation error, not half a GRIB packing interval.
    tolerance=np.abs(np.spacing(expected.astype(np.float32)).astype(np.float64))+1e-10
    require((np.abs(values-expected)<=tolerance).all(), "independent simple-packing mismatch")
    coords=[(round(h["north"]-y*h["step"],6),round(h["west"]+x*h["step"],6))
            for y in range(h["ny"]) for x in range(h["nx"])]
    return dict(coords=coords,values=values.tolist(),step=2.0**h["binary"]*10.0**(-h["decimal"]),
                decoder="GDAL_GRIB_NATIVE_SIMPLE_PACKING_CROSSCHECK",
                max_abs_packing_error=error,unit=h["unit"],operational=False)
