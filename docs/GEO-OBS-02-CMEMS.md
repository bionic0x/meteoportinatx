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

The SST E1b local probe fixes 2026-12-18, version 202611, part default, UHR SST and anomaly, exact existing discovery envelope. Native variables analysed_sst and analysis_error in kelvin, mask dimensionless, anomaly in Celsius (temperature difference equivalent numerically to K). The PUM issue 2.0 July 2026 p22 documents mask sea=1; conservatively accept exact 1 only. Inspect native coordinates, same grid and one day, <=5000 cells, finite valid SST and nonnegative error, area-proxy cosine-latitude weights; preserve joint anomaly validity and null on no valid data. 2 MiB maximum per subset file verified after transfer, not a network bandwidth guarantee. No nearest coastal cell substitution. No provider download or local credentials had been tested at that date (19 Dec 2026; see the acquisition of 20 Dec below). Original source SHA remains null; local NetCDF subset SHA is distinct. Synthetic regression runs in public CI only. No raw-data publication until product licence/attribution review.

```sh
python -m pip install copernicusmarine==2.4.1
python scripts/geo_obs_cmems_sst_probe.py --self-test
# Local authorized environment only: set COPERNICUSMARINE_SERVICE_USERNAME
# and COPERNICUSMARINE_SERVICE_PASSWORD securely; never commit them.
python scripts/geo_obs_cmems_sst_probe.py --authenticated --out cmems-sst-20261218
```

Marine credentials are not CDSE S3 credentials. See https://help.marine.copernicus.eu/en/articles/4220332-how-to-register-for-copernicus-marine-service and https://help.marine.copernicus.eu/en/articles/8185007-copernicus-marine-toolbox-credentials-configuration . PUM: https://documentation.marine.copernicus.eu/PUM/CMEMS-SST-PUM-010-004-012.pdf . Use private folder for receipt and subset files. PORTUS remains quarantined; no operational claims.

## Acquisition security migration (20 Dec 2026)
Historical catalogue and local pilot instructions above identify their original 2.4.1 client. For future authorized SST/anomaly field acquisition install `copernicusmarine==2.5.3`; the new guard requires exact 2.5.3 and semver>=3.2.0. #628 tested installed 2.5.3/semver 3.2.2. Current SST acquisition now requires two exact-variable dry-run receipts with status 001, <=2 MiB estimated file each and <=16 MB aggregate estimated transfer (not a hard bandwidth cap), then exact status 000 and actual file cap. No retries, out path outside repository. Keep original day/version/part/catalogue references; no change to earlier receipts. At the time of that change no authenticated acquisition had run; the first one is recorded in the next section.

## Adquisición real del 20-12-2026 y relectura independiente

**Es un diagnóstico histórico de un solo día (campo del 18-12-2026), no la temperatura actual del mar.** No es un aviso, no alimenta ninguna previsión y no representa la temperatura en la cala.

Sí hubo adquisición real autenticada. Procede de la rama `geo-obs-01-contract-probe`; sus recibos públicos solo contienen huellas y estados:

| Paso | Ejecución | Artefacto (SHA-256 del ZIP) | Resultado |
|---|---|---|---|
| Recorte ARCO de SST y anomalía, archivado en privado | 50637337239 | 17370339559 (`d0d2f2f0c861071a48233738b633f51f5e137c9d9fef8acb6003c080b141c357`) | `REAL_AUTHENTICATED_SUBSETS_PRIVATE_READBACK` |
| Originales nativos diarios, archivados en privado | 50640373046 | 17371939204 (`07763953e051d42d8f2683cc906fe787b8b6d7cc61a8a97b4d7f6c9121851d23`) | `PARTIAL_OR_BLOCKED`: los bytes se guardaron, pero la comparación se detuvo con `KeyError` por los nombres `lat`/`lon` |

La comparación se repitió después fuera de la CI con el alias de coordenadas corregido y se anotó en #501: paridad exacta de las cuatro variables en 3.564 celdas (2.911 de mar). Los atributos temporales globales de ARCO apuntaban a noviembre de 2026 y no cuadran con el campo; los del original nativo sí (SST: 17-12 19:00 a 18-12 07:00 UTC; anomalía: 17-12 21:00 a 18-12 06:00 UTC). La fecha de publicación del proveedor sigue UNKNOWN.

`scripts/geo_obs_cmems_sst_restore_gate.py` convierte esa comprobación manual en una relectura reproducible. `.github/workflows/geo-obs-cmems-sst-replay.yml` la ejecuta solo al integrar en `release/0.8.0-dev`:

1. lee de Drive cinco objetos por ruta, tamaño y SHA-256 fijados (recibo, dos recortes ARCO y dos originales nativos), sin escribir;
2. rehace el diagnóstico original y exige los mismos recuentos;
3. compara cada celda con el original nativo sin interpolar, y comprueba unidades, máscara y cobertura temporal.

No usa la clave marina ni consulta al proveedor. Publica huellas, recuentos, unidades, cobertura y estados; nunca temperaturas ni rutas. Cualquier ausencia o diferencia termina en `UNKNOWN` o `NATIVE_PARITY_HOLD`. **Hasta que exista un recibo de esa ejecución, la relectura en la nube está pendiente**: las pruebas del repositorio usan ficheros sintéticos.

La paridad demuestra que se conserva el mismo dato que distribuyó Copernicus Marine. No demuestra que la temperatura sea correcta.

### Resolución efectiva e incertidumbre documentadas

Fuentes consultadas el 24-12-2026:

- QUID, edición 8.0, 29-05-2026 (aprobada el 22-09-2026): https://documentation.marine.copernicus.eu/QUID/CMEMS-SST-QUID-010-004-006-012-013.pdf (SHA-256 `687dce63d4363df640204fa7719b5f1c427ed5e20d0317106f341b8469e74120`).
- PUM, edición 3.0, noviembre de 2026: https://documentation.marine.copernicus.eu/PUM/CMEMS-SST-PUM-010-004-012.pdf (SHA-256 `a42675e88b52aaa49ade606650a5ba17a81fe4eb12a16ceabbf62c9c01f3059d`). Sustituye a la 2.0 citada arriba y mantiene `1 = sea`.

| Cuestión | Qué dice la fuente | Consecuencia aquí |
|---|---|---|
| Resolución efectiva | **Sin cifra: UNKNOWN.** El QUID (p. 34) explica que, antes de 2024, usar el campo de 1/16° como estimación inicial estaba «inherently limiting the effective resolution of the resulting L4 UHR product to below its nominal 1/100° resolution». Desde 2024 una red neuronal busca mejorarla, sin declarar el valor alcanzado | El paso de malla de 1/120° no es la resolución real |
| Suavizado | Correlación espacial de 5 km, radio de influencia de 20 km y observaciones del mismo día y de los dos anteriores (QUID, p. 15) | Celdas vecinas no son medidas independientes; puede haber relleno con datos de días previos |
| Exactitud regional | Frente a boyas a la deriva, 2024–2025, 15.476 parejas: sesgo −0,030 ± 0,004 °C y RMSD 0,32 ± 0,01 °C (QUID, tabla 3, p. 18) | Cifra de todo el Mediterráneo; no es la incertidumbre en Portinatx ni cerca de la costa, que queda UNKNOWN |
| `analysis_error` | «estimated error standard deviation of analysed_sst» (PUM, p. 11), en kelvin | Error de interpolación por celda. Su media no es la incertidumbre de la media de la zona |
| Qué temperatura es | SST de fundación, nocturna y centrada en las 00:00 UTC (PUM, p. 6) | No es la temperatura diurna de la superficie |
