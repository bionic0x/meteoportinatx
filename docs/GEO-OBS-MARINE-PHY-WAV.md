# GEO-OBS Marine · PHY/WAV P0 (private research / investigación privada)

Related: #501, #413, #432. This is a separate pilot; the exact existing SST/anomaly acquisition and replay remain unchanged. No operational integration, ledger admission, PORTUS calls, public values, recurring schedule, credentials provisioning, quota increase or deployment. Main and native protected branches are out of scope.

## Contract / Contrato

Four candidate subsets, existing GEO-OBS-02 envelope [1.25, 38.95, 1.80, 39.40] (west,south,east,north), 72 hourly samples:

| Stream | Product | Dataset | Candidate variables |
|---|---|---|---|
| currents | MEDSEA_ANALYSISFORECAST_PHY_006_013 | cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m | uo, vo |
| sea_level | MEDSEA_ANALYSISFORECAST_PHY_006_013 | cmems_mod_med_phy-ssh_anfc_4.2km-2D_PT1H-m | zos |
| temperature | MEDSEA_ANALYSISFORECAST_PHY_006_013 | cmems_mod_med_phy-temp_anfc_4.2km-2D_PT1H-m | thetao |
| waves | MEDSEA_ANALYSISFORECAST_WAV_006_017 | cmems_mod_med_wav_anfc_4.2km_PT1H-i | VHM0, VTPK, VMDR, VTM10 |

Product and dataset identifiers checked against official services pages. Candidate variable IDs, actual native temporal support, version, depth, unit spellings and direction convention must be confirmed from fresh exact catalogue and real file metadata; no automatic substitutions. PHY represents tides according to product description; do not sum a tide estimate without checking vertical datum and component definition. VTM10 energy period is not VTPK peak period. No coastal transfer, run-up, current safety, direct observation or independent model consensus claim.

- Metadata / catalogue: https://data.marine.copernicus.eu/product/MEDSEA_ANALYSISFORECAST_PHY_006_013/services
- PHY description: https://data.marine.copernicus.eu/product/MEDSEA_ANALYSISFORECAST_PHY_006_013/description
- WAV: https://data.marine.copernicus.eu/product/MEDSEA_ANALYSISFORECAST_WAV_006_017/services
- Toolbox 2.4.1 response types: https://toolbox-docs.marine.copernicus.eu/en/v2.4.1/response-types.html

The 4.2 km nominal grid represents regional open water, not the cove. Regional area-proxy cosine-latitude summaries are made on a fixed intersection of finite physically admissible native cells across the entire window, with joint support for U/V. Every hour retains the finite/eligible count and every field the fixed indices, units and full grid denominator. This is NOT a verified wet mask; static bathymetry, coast geometry and independent observations are required before promotion. Wave direction is a circular mean of native values (no assumed from/to conversion); near cancellation is unknown. A real zero is preserved. No old snapshot fallback. Time gaps, duplicate coordinates, unrecognized units or unexpected depth axes fail closed. No interpolation or nearest-cell substitution. The time coordinate is valid time, not a provider-attested initialization. No forecast/analysis attribution, skill score or prospective credit without original cycle metadata.

## Run locally only / Ejecución exclusivamente local

Prerequisites: legitimately authorized Marine account, separate from CDSE S3; product-specific terms and private acquisition approval reviewed by the owner; private directory outside the repository. No permission changes are made here. Keep exact terms bytes and provenance privately; the plan's terms digest and permission reference are operator attestations, not independent legal verification. Never store credentials in the plan, Git or chat.

Install the new exact research acquisition client (previous 2.4.1 receipts remain historical):
```sh
python -m pip install copernicusmarine==2.5.3
python -m unittest discover -s tests -p test_geo_obs_marine_phy_wav.py -v
```

Generate fresh public catalogue receipts for both products using the official client, only after confirming the intended acquisition budget. Save stdout JSON as PRODUCT_ID.json in an external private catalogue directory. Example command:
```sh
copernicusmarine describe --product-id MEDSEA_ANALYSISFORECAST_PHY_006_013 --return-fields all --max-concurrent-requests 2 --disable-progress-bar --raise-on-error
```

For each of the four stream keys, prepare an external JSON plan with a top-level start (hour-aligned explicit UTC ISO timestamp) and streams object. Each stream has exactly these keys: version (six-digit actual pinned version string), part (exact part), catalogue_sha256 (digest of the corresponding original metadata bytes), terms_sha256 (digest of archived exact terms), permission_reference (private approval reference without secrets), private_acquisition_authorized (true only following actual approval). Do not copy the synthetic test fixtures as real permissions. The connector checks product/dataset/version/part, catalogue hash, and exact candidate variables on one subset service. A missing or ambiguous version or variable blocks the plan. It does not silently choose latest. No actual version for WAV is claimed by this PR.

Set COPERNICUSMARINE_SERVICE_USERNAME and COPERNICUSMARINE_SERVICE_PASSWORD in the local authorized environment using secure configuration, not command-line literals. Then run:
```sh
python scripts/geo_obs_marine_phy_wav_probe.py --authenticated --plan /private/marine/plan.json --catalogues /private/marine/catalogue --out /private/marine/new-capture
```

The output must be new and outside the repo. For each stream dry run must return status 001 and the exact variable list, positive estimated file/transfer sizes, <=8 MB-equivalent file and <=64 MB aggregate estimated transfer. No retry; estimated budget is not a hard network-byte cap. Actual file is checked against an 8 MiB disk cap after transfer. A subset SHA is not a provider original-file SHA; failed/partial bytes remain private, not promoted. Preserve receipt and exact subset originals, then independently restore and rehash under existing archive policy. Restoration is explicitly false until independent evidence. Missing credentials yield UNKNOWN before importing the client or contacting provider. Unknown fields never reuse yesterday's values. Receipts and derived values are private, never served by the public dashboard.

ES: el piloto no modifica los permisos ni acredita adquisición. Cada conjunto se congela por versión y parte, se limita a 72 horas y se valida sin inventar cobertura. El hash del subconjunto descargado no es el hash del fichero original del proveedor. El ciclo inicial y la máscara marina siguen pendientes. El nivel del mar requiere datum; no se suma la marea por defecto. No representa la cala.

## Acceptance / Aceptación

- Offline adversarial regression: wrong catalogue/version/part/permission, missing credentials, unknown/oversized dry run, incomplete time axis, duplicate coordinate, unit mismatch, joint support and real zero, circular direction/cancellation.
- Actual E1b: four authentic subset files with archived catalogue/terms, download receipt, exact SHA, independent byte restore and documented successful dry runs. Existing SST #432 acquisition remains separately required.
- E2: independent wet mask and depth, native time support, wave direction convention, SSH datum/tidal semantics, provider original provenance and cycle evidence; evaluate each stream independently.
- E3+: frozen model comparisons, independently authorized SOCIB/instrumental observations, climatology baseline with common years and support; no operational gate changes before approval.

No data acquired and no real provider dry run in this PR. Dedicated CI uses synthetic data only. No scientific or operational promotion.

## Security migration
#628 actual package candidate passed with Toolbox 2.5.3 and semver 3.2.2, 19 subset arguments, response-class synthetic contract and original regressions (run 50633555424). Current private PHY/WAV and SST acquisition guards require exact 2.5.3 and semver>=3.2.0. No new provider auth, live dry run, licence approval or data acquisition is implied. Historical catalogue and capture receipts remain unchanged. Current migration requires new exact-head tests.
