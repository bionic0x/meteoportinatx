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
