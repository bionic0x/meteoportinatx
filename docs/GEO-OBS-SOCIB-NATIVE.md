# GEO-OBS SOCIB native catalogue / Catálogo nativo

Refs #587, #501, #586. Separate experimental branch from release/0.8.0-dev. Two public catalogue XML requests, December 2026 fixed; 1 MiB accepted per response, no redirects, no retry, 15s socket timeout plus 3min workflow cap. No NetCDF, OPeNDAP arrays, PORTUS, credential/permission changes, public model values, deployment or recurrent schedule.

## Exact metadata sources

- WMOP: https://thredds.socib.es/thredds/catalog/operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2026/12/catalog.xml
- SAPO: https://thredds.socib.es/thredds/catalog/operational_models/oceanographical/wave/model_run_aggregation/sapo_pitiuses/files/2026/12/catalog.xml

WMOP path corrected against the official historical dataset identity and OPeNDAP header https://thredds.socib.es/thredds/dodsC/operational_models/oceanographical/hydrodynamics/model_run_aggregation/wmop_surface/files/2026/07/roms_wmop_surface_20260719.nc.html . This proves the historical native file hierarchy, not the current monthly catalogue availability. Both endpoints remain candidate monthly catalogues; direct browser retrieval failed. Preserve previous receipts 17365881025 and 17368529220 unchanged. No live inventory yet. The workflow preserves returned public metadata and canonical receipt (hash of canonical JSON before receipt hash is added). Only explicit native path/filename matches qualify; a filename date/cycle is NOT a verified initialization, and catalogue modified time is NOT an independent prospective publication witness. No rolling best/latest fallback. Missing, invalid, redirect, oversize or duplicate identity remains UNKNOWN. A successful catalogue is not permission or actual data availability. Offline synthetic CI is separate from network evidence and cannot substitute for it.

## Execution

```sh
python scripts/geo_obs_socib_catalogue_probe.py --self-test
python scripts/geo_obs_socib_catalogue_probe.py --out /private/socib/new-catalogue
```

The second command is public metadata only. GitHub CI runs these two bounded metadata requests exclusively on the named same-repo PR branch and isolated release base; never on main or a recurring trigger. Original public catalogue bytes and receipt are retained as a workflow artifact, not a private archive readback. No provider field bytes in CI.

## Next gates

- Confirm actual exact native run using provider header metadata; preserve calendar, run/valid time and availability independently.
- Verify product-specific terms, upstream forcing, attribution and private destination before any field read. No access to quarantined PORTUS.
- SAPO nominal 450 m Pitiusas native grid, northern edge approximately 39.3055 degrees; the CMEMS box reaches 39.40. Need common wet support, no extrapolation. Compare only physically equivalent periods and directions.
- WMOP: resolve native depth, staggered grids/rotation, datum, temporal support; no comparison against CMEMS without same support.
- Actual bounded subset, exact hashes and independent private restore before E1b; physical and independent instrumental validation separate.

ES: el catálogo no acredita adquisición marina ni habilidad predictiva. No se equipara la fecha del nombre del fichero con el ciclo real. La consulta no reactiva PORTUS ni cambia permisos. Si no responde, UNKNOWN; no se usa el catálogo móvil best como sustituto.


## Bounded transport follow-up, 2026-12-21

Original monthly metadata trial 50633975592 and its retry did not yield
the exact December XML catalogues. Original receipts remain immutable.
A public THREDDS catalogue for a different WMOP surface hierarchy and the
IOC ODIS resource record confirm product discovery, not the native
forecast-run identity or availability for this target month.

The next trial keeps the two original exact URLs, rejects redirects,
makes no retries, and uses an explicit 40-second socket timeout per
request (default CLI remains 15 s) within the existing 3-minute workflow
cap. Records monotonic elapsed time and distinguishes direct/wrapped
timeouts from HTTP or other URL errors. A timeout is UNKNOWN, not a
successful empty catalogue. The old 1 MiB cap, native path checks,
no field access, no latest/best fallback and all promotion limits remain.
Synthetic regression checks that both timeout forms fail closed.

Public discovery references:
- https://thredds.socib.es/thredds/catalog/operational_models/oceanographical/hydrodynamics/wmop_surface/catalog.html
- https://catalogue.odis.org/view/2032
