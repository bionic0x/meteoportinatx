# Native IFS radiative interval — Grandvalira

Independent local GDAL/raw GRIB2 PDT check (19 Dec 2026) on exact verified archives from #338. Both archive CRC/SHA-256 and every successful raw response or field SHA-256 verified. For strd/ssrd template 4.8, statistical processing 1, start lead 0 h, end leads 9 and 12 h, hour unit and same reference cycle. Use ECMWF parameter definitions (J/m²), not GDAL's generic W/m² label. The source grid is spherical lat/lon 0.25 degrees, not EPSG:4326; checked exact grid centers. No interpolated snow state.

| Grid lat/lon | 15–18Z LW down W/m² | SW down W/m² | API hourly GHI mean W/m² | Skin °C 15Z / 18Z | SWE mm | Snow albedo at 18Z |
|---|---:|---:|---:|---:|---:|---:|
| 42.5 / 1.5 | 287.797685 | 12.136296 | 11.333333 | -1.546 / -3.910 | 19.53125 | 0.751953 |
| 42.5 / 1.75 | 263.525093 | 18.204444 | 17.666667 | -1.796 / -6.910 | 23.4375 | 0.666016 |

Interval is (A12-A9)/10800 seconds. Native/API GHI difference 0.802963 and 0.537778 W/m², respectively. Do not equate closely matching GHI with identical forecasts or measurements. Skin temperature is a model grid-box surface parameter, not verified snow surface temperature; SWE is grid-box water equivalent, not piste snow depth. No actual melt, hourly longwave or snow retention estimate.

The new ecCodes implementation independently checks parameter IDs, reference/validity times, forecast step units, accumulation metadata, grid and exact native points, archived partition hashes and matching GHI interval. Workflow requires agreement with GDAL interval results within 0.01 W/m². ecCodes CI pending. No new provider requests. Restore from exact artifacts or preserved private copies before expiry.

Official parameter definitions: https://codes.ecmwf.int/grib/param-db/?id=175 ; https://codes.ecmwf.int/grib/param-db/?id=169 ; https://codes.ecmwf.int/grib/param-db/141 ; https://codes.ecmwf.int/grib/param-db/32 ; https://codes.ecmwf.int/grib/param-db/235 .
