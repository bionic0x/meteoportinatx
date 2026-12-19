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
