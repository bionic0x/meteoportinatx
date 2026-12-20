# EMODnet native geometry and vertical evidence / geometría y datum

Refs #501, #596, #594. Offline private audit, not a second operational acquisition connector. Existing src_bathy remains untouched. Official EMODnet documentation https://emodnet.ec.europa.eu/en/bathymetry describes the 1/16 arc-minute DTM and LAT reference; https://emodnet.ec.europa.eu/en/emodnet-web-service-documentation describes WCS. These general documents do not establish which exact version or vertical datum the current unversioned emodnet__mean coverage actually returned. The native angular grid is not a fixed 115 m square at every latitude.

## Inputs and provenance

Obtain the exact authorized subset and product/coverage metadata and terms privately (no acquisition implemented here). Preserve original bytes before inspecting, outside the repo, no resampling, no sidecars. Scope matches existing Portinatx WCS envelope W/S/E/N = 1.42/39.06/1.64/39.22. The plan is an external JSON object with exactly raster_sha256, metadata_sha256, terms_sha256, coverage_id (emodnet__mean), product_version, vertical_datum (LAT or MSL), units (m), sign_convention (negative_below_datum), private_acquisition_authorized (true only after actual permission), source_url (official WCS), permission_reference (non-secret). Those product/vertical/permission fields are operator attestations, not independently proven by hash matching. Keep original metadata and terms bytes. No synthetic plan represents real permissions.

```sh
python -m pip install numpy==2.2.6 rasterio==1.4.3
python scripts/geo_obs_emodnet_native_audit.py --raster /private/bathy/subset.tif --metadata /private/bathy/metadata.xml --terms /private/bathy/terms.txt --plan /private/bathy/plan.json --out /private/bathy/new-receipt.json
```

All input and output paths must be outside repository. No overwrite. Cap 16 MiB per input and 100000 native raster cells. Audit expects single-band floating GeoTIFF, embedded EPSG:4326, north-up native spacing 1/960 degree, pixel semantics declared, bounds within one grid cell of request, unscaled values. GDAL corner affine, actual bounds and edge deltas preserved, no geometry reconstructed from request. Rasterio MemoryFile reads the supplied bytes directly. Unknown on missing CRS, wrong bounds, unexpected units, invalid step, wrong hash, or no negative datum values. The mask reports below-datum proxy only; neither a wet mask nor water column depth. Nonnegative values are not automatically land. Source/quality layers absent; no claim of independent bathymetric quality. No automatic LAT/MSL conversion or water-level addition. Original provider tile SHA remains null; subset digest distinct. Receipt has canonical hash. A geometry read is not restoration or prediction evidence.

## Next gates

- Actual version-pinned public coverage metadata + native private GeoTIFF and exact datum/sign/units evidence, independent restoration of original bytes.
- Source/quality layers (survey vs interpolation vs GEBCO etc.), coastline consistency, datum reconciliation with sea level, native cell transects with gaps and real positions.
- Derive shoreline-normal geometry and parallel-contour validity; connect #596 only with explicit physical support and independently validated input. Do not equate idealized energy transfer with actual cove wave heights.

ES: el diagnóstico mantiene el afín y los límites reales del raster; no ajusta la cuadrícula a la caja solicitada. El datum del plan sigue siendo declaración del operador respaldada por bytes archivados, no verificación independiente. No hay datos marinos reales, descarga, cambio de permisos, PORTUS, publicación ni despliegue en este PR.


## Alternative version-pinned ERDDAP pilot (separate source contract)

Official metadata https://erddap.emodnet.eu/erddap/info/bathymetry_dtm_2024/index.html identifies DTM 2024, DOI 10.12770/cf51df64-56f9-4a99-b1aa-36b8d7b743a1, EPSG:4326, negative signed elevation relative to LAT, resolution 1/960 degree and data redistribution terms (not intended for navigation or safety at sea). EMODnet terms https://emodnet.ec.europa.eu/en/terms-use-emodnet-online-services-data-and-data-products generally license created products CC BY 4.0 unless otherwise indicated. Review exact product terms and preserve attribution. The versioned NetCDF endpoint is NOT the unversioned WCS raster. No claim that these are byte-identical products.

Local private acquisition only: two requests maximum, metadata first, exact indexed subset second only after metadata checks pass. No redirects/retries, per-response 16 MiB cap, 30s socket timeout. Save original bytes outside repo with terms, SHA-256 and receipt, no public CI upload of fields. In this session WCS DescribeCoverage and ERDDAP field request were inaccessible; the ERDDAP HTML metadata was inspected via web, not archived as original bytes. No live NetCDF obtained.

Native index support latitude 23098–23250 inclusive, longitude 35923–36133 inclusive, 153 x 211 = 32283 cells, all centres strictly inside the existing bbox. Variables elevation, value_count, cdi_index, interpolation_flag, stdev, elevation_min, elevation_max. Exact axis and alignment checks; no resampling. Below-LAT is not a wet mask. Quality candidate requires noninterpolated flag, positive integral count, integral nonnegative CDI index, nonnegative finite stdev and consistent min/mean/max. CDI index has NOT been resolved to actual sources; do not call candidates surveyed cells. Standard deviation is not calibrated uncertainty. Real water column depth needs water level on the same datum.

```sh
python -m pip install numpy==2.2.6 scipy==1.15.3 xarray==2025.6.1
python scripts/geo_obs_emodnet_erddap_probe.py --authorized --terms /private/bathy/terms.txt --terms-sha256 EXACT_ARCHIVED_SHA256 --permission-reference OWNER_APPROVAL_REFERENCE --out /private/bathy/new-dtm2024
```

The permission reference is an operator attestation, not a licence validation service. Offline mock tests do not acquire authentic fields. No provider data on GitHub Actions. Next: actual private subset, independent restore, resolve CDI source mapping, native transects with independently checked coastline and datum. No E1b or operational promotion.

ES: alternativa NetCDF versionada, separada del GeoTIFF WCS. Conserva siete capas de calidad y procedencia sin interpolación propia. Sin descarga real ni restauración certificada todavía.
