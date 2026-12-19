"""RC4 terrain: explicit point-wise bilinear sampling, independent of warp window extent."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import alp_rc4_glo30_reconstruct as dem
import alp_rc4_station_multiscale as multi

TOLERANCE_M = 1e-8


def interpolate_cell(values, row, col):
    """Fractional indices refer to pixel centres, not outer pixel corners."""
    if not math.isfinite(row) or not math.isfinite(col):
        return float("nan")
    i, j = math.floor(row), math.floor(col)
    if i < 0 or j < 0 or i+1 >= len(values) or j+1 >= len(values[i]):
        return float("nan")
    a,b,c,d = (float(values[i][j]), float(values[i][j+1]),
               float(values[i+1][j]), float(values[i+1][j+1]))
    if not all(multi.usable(v) for v in (a,b,c,d)):
        return float("nan")
    u,v = col-j,row-i
    return (1-v)*((1-u)*a+u*b)+v*((1-u)*c+u*d)


def coordinates(row, col, half):
    """Absolute UTM grid indices, so nested windows share exact coordinates."""
    for i in range(row-half,row+half+1):
        yield ([(dem.X0+(j+.5)*dem.PIXEL) for j in range(col-half,col+half+1)],
               [dem.Y0-(i+.5)*dem.PIXEL]*(2*half+1))


def grid(src_values, inverse, project, row, col, half):
    result = []
    for xs,ys in coordinates(row,col,half):
        lons,lats = project(xs,ys)
        line = []
        for lon,lat in zip(lons,lats):
            c,r = inverse(lon,lat)
            line.append(interpolate_cell(src_values,r-.5,c-.5))
        result.append(line)
    return result


def compare_windows(wide, narrow):
    half = multi.HALF-dem.HALF
    crop = [row[half:half+dem.SIZE] for row in wide[half:half+dem.SIZE]]
    if len(crop)!=dem.SIZE or len(narrow)!=dem.SIZE:
        raise ValueError("unexpected nested windows")
    if any(len(r)!=dem.SIZE for r in crop+narrow):
        raise ValueError("unexpected narrow width")
    differences = []
    for a,b in zip(crop,narrow):
        for x,y in zip(a,b):
            if not (multi.usable(x) and multi.usable(y)):
                return {"state":"UNKNOWN","max_cell_difference_m":None,"n":len(differences)}
            differences.append(abs(x-y))
    maximum = max(differences)
    return {"state":"PASS" if maximum<=TOLERANCE_M else "REVIEW",
            "max_cell_difference_m":maximum,"n":len(differences)}


def evaluate(tile,manifest):
    import rasterio
    from rasterio.warp import transform

    raw = manifest.read_bytes()
    doc = json.loads(raw)
    pins = [r["sha256"] for r in doc["entradas"]["glo30"] if r["archivo"]==dem.TILE+".tif"]
    if (pins!=[dem.EXPECTED_SHA256] or dem.sha(tile)!=dem.EXPECTED_SHA256
            or doc["crs_trabajo"]!=dem.CRS
            or doc["caja_utm"]!=[325080,4644450,493560,4790070]
            or doc["rejillas"]["V3"]["dx_m"]!=dem.PIXEL
            or not set(multi.RADII)<=set(doc["parametros"]["tpi_radios_m"])):
        raise ValueError("manifest or source mismatch")
    rows={}
    with rasterio.open(tile) as src:
        if src.crs.to_epsg()!=4326 or src.count!=1:
            raise ValueError("unexpected source raster")
        values=src.read(1,masked=True).astype("float64").filled(float("nan"))
        inv=~src.transform

        def project(xs,ys):
            return transform(dem.CRS,"EPSG:4326",xs,ys)

        def inverse(lon,lat):
            return inv*(lon,lat)

        for sid,station in sorted(dem.STATIONS.items()):
            x,y=transform("EPSG:4326",dem.CRS,[station["lon"]],[station["lat"]])
            _,_,i,j=dem.window_origin(x[0],y[0])
            narrow=grid(values,inverse,project,i,j,dem.HALF)
            wide=grid(values,inverse,project,i,j,multi.HALF)
            check=compare_windows(wide,narrow)
            west=dem.X0+(j-multi.HALF)*dem.PIXEL
            north=dem.Y0-(i-multi.HALF)*dem.PIXEL
            rec=multi.describe(wide,west,north,x[0],y[0])
            small=dem.measure(narrow)["tpi_1000m_m"]
            big=rec["tpi_m"]["1000"]
            rec.update(station=station,grid_index=[i,j],nested_window_check=check,
                       tpi_1km_difference_m=big-small if big is not None and small is not None else None,
                       approved_for_m2=False)
            rows[sid]=rec
    if dem.sha(tile)!=dem.EXPECTED_SHA256 or manifest.read_bytes()!=raw:
        raise ValueError("source changed")
    return {"schema":"alp-rc4-exact-station-grid/1","operational":False,
            "source_sha256":dem.EXPECTED_SHA256,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
            "sampling":"exact point coordinate transformation, explicit four-source-pixel bilinear interpolation",
            "crs":dem.CRS,"pixel_m":dem.PIXEL,"nested_tolerance_m":TOLERANCE_M,
            "rasterio_version":rasterio.__version__,"gdal_version":rasterio.__gdal_version__,
            "proj_version":rasterio.__proj_version__,"stations":rows,
            "scope":"new deterministic sampling method; not historical V3 byte identity or scientific calibration"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tile",type=Path,required=True)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--download",action="store_true")
    args=parser.parse_args()
    if args.download:
        dem.acquire(args.tile)
    result=evaluate(args.tile,args.manifest)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(result,allow_nan=False))


if __name__=="__main__":
    main()
