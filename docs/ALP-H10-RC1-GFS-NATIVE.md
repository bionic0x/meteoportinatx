# Native GFS radiation / radiación nativa GFS

Bounded retrospective pilot for the explicit 18 December 2026 06 UTC GFS025 cycle, forecast leads 9, 10, 12. NOMADS surface DLWRF and DSWRF subset, raw GRIB2 and hash, ecCodes parameter, cycle, statistic, units, interval and nearest-grid coordinates. No downscaling or slope correction. Multi-hour averages are NOT hourly forcing and are not differenced as cumulative J/m2. Coverage and decoding must be established by the actual workflow. No automatic retries or operational publication.

ES: piloto retrospectivo, no constituye previsión prospectiva ni se combina con GFS Seamless u otros modelos. Selección de una celda nativa en Font-Romeu. No se asume disponibilidad de NOMADS ni se rellenan campos ausentes. Dependencia ecCodes aún no fijada; pendiente reproducibilidad de versión y auditoría del decodificador.

Sources: https://www.nco.ncep.noaa.gov/pmb/products/gfs/nomads/ ; https://www.nco.ncep.noaa.gov/pmb/docs/grib2/grib2_doc/grib2_table4-2-0-5.shtml ; https://nomads.ncep.noaa.gov/info.php?page=opendap_grib_migration

## RC2 candidate — packing uncertainty and horizon

For simple packing, record the decoder's packingError and scale metadata. For nested averages over n and m consecutive hours with a common origin, the propagated absolute packing bound is n*error_a + m*error_b. Intersect with the physical domain [0,1600] W/m2; reject empty intersections. A negative raw residual compatible with zero remains interval-only, with mean_w_m2=null, never a zero scalar. Unknown or unsupported packing cannot rescue a negative residual. Packing uncertainty is not forecast uncertainty. No automatic H10 ingestion of interval-only values.

Manual full_72h dispatch requests leads 1–72 of the same frozen GFS cycle. Default PR pilot still requests six leads; no automatic 72-hour acquisition. Wait ten seconds between NOMADS requests per https://nomads.ncep.noaa.gov/info.php?page=gribfilter ; stop on rate limit, preserve missing intervals and raw receipts. Actual 72-hour coverage depends on source availability.

ES: el error de empaquetado no es incertidumbre meteorológica. Se conserva el residuo original y su intervalo físico compatible; no se sustituye por cero. La ampliación de horizonte es manual y retrospectiva, no una previsión prospectiva. ECMWF mantiene su resolución temporal nativa de tres horas para este horizonte; no se replica cada promedio como tres datos horarios.
