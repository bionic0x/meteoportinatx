# GEO-OBS-02 — Marine context / Contexto marino (research only)

Target 0.8.0, independent draft. No PORTUS unquarantine, marine alarm, H10/A1 integration, deployment or forecast weights. The metadata contract is a catalogue receipt, not the snow observation schema. Shared principles: exact product/dataset/version, timestamps, coverage, provenance, uncertainty, licence/attribution, hash, and no fabricated zero. No snow-specific fields reused.

## E0 documented products

- SST_MED_PHY_L4_NRT_010_004 (DOI 10.48670/moi-00172): daily night/foundation SST L4, 0.01 degree and 1/16 degree, SST anomalies against 1991–2020. Dataset names pinned in probe; legacy product SST_MED_SST_L4_NRT_OBSERVATIONS_010_004 is not silently treated as identical. L4 is satellite-derived optimally interpolated analysis, not an instantaneous raw observation or a buoy measurement. Coastal land mask and interpolation uncertainty must be retained. No assumption of exact Portinatx cove resolution.
- MEDSEA_ANALYSISFORECAST_PHY_006_013: 4.2 km model analysis/forecast, temperature, currents and mixed-layer depth. Forecast and analysis require distinct provenance, forecast issue time and valid time. Not independent observational truth. 3D temperature and actual layer thickness/depth are required to derive heat content; SST alone cannot support OHC.
- Long-term candidate SST_MED_SST_L4_REP_OBSERVATIONS_010_021: separately reviewed retrospective baseline, not interchangeable with NRT, not yet probed.

Official product links:
- https://data.marine.copernicus.eu/product/SST_MED_PHY_L4_NRT_010_004/services
- https://data.marine.copernicus.eu/product/MEDSEA_ANALYSISFORECAST_PHY_006_013/services
- https://data.marine.copernicus.eu/product/SST_MED_SST_L4_REP_OBSERVATIONS_010_021/description
- https://toolbox-docs.marine.copernicus.eu/en/stable/usage/describe-usage.html
- https://help.marine.copernicus.eu/en/articles/4444611-citing-copernicus-marine-products-and-services

Public product service pages were checked 2026-12-19. Product-specific licence, citation and QUID/PUM must be recorded before redistributing any values. The probe only requests public catalogue metadata using official client 2.4.1; no login or ocean-field retrieval. E0 documented, E1a pending real receipt, E1b pending bounded actual subset/identity/hash, E2 requires wet mask, units, grid support, missing data and temporal QC. E3/E4/E5 require independent observations and frozen evaluations.

## Run

```sh
python -m pip install copernicusmarine==2.4.1
python scripts/geo_obs_cmems_catalogue_probe.py --self-test
python scripts/geo_obs_cmems_catalogue_probe.py --out cmems-catalogue
```

AOI is a provisional offshore context bounding box around Portinatx, not a pure-sea polygon. Before E1b, select the actual wet cells and spatial support at native resolution, keep distance to coastline and no implicit nearest-land substitution. Subset one recent day of SST/anomaly; report units/uncertainty, native coordinates, finite wet-cell coverage and byte hashes. MEDSEA later: preserve run/valid time and compare against independent observations when available. No assumption that its 4.2 km grid resolves inlet dynamics or local safety conditions.

ES: el catálogo L4 aporta contexto térmico y anomalías, no observación directa en la cala. La física MEDSEA es modelo, no verdad observacional. No se estimará OHC desde SST sola. Sin credenciales, cron, despliegue ni acceso raster en este sprint. Los datos marinos no se mezclarán con el contrato nival ni reactivarán PORTUS.


## E1a verified 2026-12-19 and E1b local pilot

Run 50498846210, artifact 17314376413, ZIP SHA-256 0d8f0e94512216de7c43165b59018b423fe157120be4009b139283101538a868, 22715 bytes. ZIP CRC, canonical receipt SHA-256 and both original metadata SHA-256 verified; private Drive metadata size and SHA-256 match. All eight expected datasets identified, 4 SST + 4 physics targets. The physics catalogue contains 29 datasets, not 29 validated data streams. Actual SST UHR geoseries grid step is approximately 0.008333333 degrees in both axes despite nominal 0.01deg identifier. 0.063deg product actual grid step 0.0625 degrees. Catalogue version label 202611 for SST and most selected physics datasets; daily tem version 202511. Do not mix nominal resolution or product version with actual grid geometry.

The SST E1b local probe fixes 2026-12-18, version 202611, part default, UHR SST and anomaly, exact existing discovery envelope. Native variables analysed_sst and analysis_error in kelvin, mask dimensionless, anomaly in Celsius (temperature difference equivalent numerically to K). The PUM issue 2.0 July 2026 p22 documents mask sea=1; conservatively accept exact 1 only. Inspect native coordinates, same grid and one day, <=5000 cells, finite valid SST and nonnegative error, area-proxy cosine-latitude weights; preserve joint anomaly validity and null on no valid data. 2 MiB maximum per subset file verified after transfer, not a network bandwidth guarantee. No nearest coastal cell substitution. No provider download or local credentials tested yet. Original source SHA remains null; local NetCDF subset SHA is distinct. Synthetic regression runs in public CI only. No raw-data publication until product licence/attribution review.

```sh
python -m pip install copernicusmarine==2.4.1
python scripts/geo_obs_cmems_sst_probe.py --self-test
# Local authorized environment only: set COPERNICUSMARINE_SERVICE_USERNAME
# and COPERNICUSMARINE_SERVICE_PASSWORD securely; never commit them.
python scripts/geo_obs_cmems_sst_probe.py --authenticated --out cmems-sst-20261218
```

Marine credentials are not CDSE S3 credentials. See https://help.marine.copernicus.eu/en/articles/4220332-how-to-register-for-copernicus-marine-service and https://help.marine.copernicus.eu/en/articles/8185007-copernicus-marine-toolbox-credentials-configuration . PUM: https://documentation.marine.copernicus.eu/PUM/CMEMS-SST-PUM-010-004-012.pdf . Use private folder for receipt and subset files. PORTUS remains quarantined; no operational claims.

## Acquisition security migration (20 Dec 2026)
Historical catalogue and local pilot instructions above identify their original 2.4.1 client. For future authorized SST/anomaly field acquisition install `copernicusmarine==2.5.3`; the new guard requires exact 2.5.3 and semver>=3.2.0. #628 tested installed 2.5.3/semver 3.2.2. Current SST acquisition now requires two exact-variable dry-run receipts with status 001, <=2 MiB estimated file each and <=16 MB aggregate estimated transfer (not a hard bandwidth cap), then exact status 000 and actual file cap. No retries, out path outside repository. Keep original day/version/part/catalogue references; no change to earlier receipts. No provider auth or live acquisition validated yet.
