# Native provider acquisition / Adquisición nativa de proveedores

## Contract
One shared acquisition layer, independent from forecast/observation consumers. Preserve source bytes first; publish immutable request/coverage/hash receipts last; verify independent Drive readback. Missing or partial data stays UNKNOWN. No operational promotion on transport checks alone. Separate reanalysis, forecasts, observations and derived products. Never archive tokens, signed URLs, or credential files.

## CDS-01 (candidate in release/0.8.0-dev)
- Reuse the repository's existing CDSAPI_KEY and archive_store.GDriveStore. The root must match the owner's MeteoPortinatx archive.
- ALICE uses exactly the 9 request blocks from the Mac acquisition: 23 variables, all 24 hours, 130 days, 71,760 fields, domain [39.5,1.0,38.7,2.0]. ALP pilot is an explicitly experimental 1–2 March 2025 request including eight snow variables.
- No new submissions while other active jobs are visible. Reuse an exact request (including area and hours) from the same account. One block per cloud run, at most 5 minutes polling; remote jobs can be resumed. No cancellation or retry storm. A separate local client must finish/stop before enabling cloud acquire; there is no cross-client atomic lock.
- Existing original without receipt, expired successful results or differing hashes fail closed. No auto-delete or overwrite. GRIB framing/count and SHA-256 are transport checks only; exact parameter/time/grid/value decoding, 00 UTC accumulation treatment and regional representativeness are required before consumers use the data.
- PR CI is offline. The authenticated job is restricted to the development release branch and requires owner variable CDS_NATIVE_ACQUIRE=activo; a push adopts only, no submit. Manual acquire is explicit. GitHub requires a workflow_dispatch definition on the default branch to reliably expose dispatch; do not change main just to bypass this. Until reviewed/registered, use existing approved workflows or the local client. No automatic schedule added to main.
- Activation: confirm existing secrets (never print), accepted CDS terms, correct Drive root, finish Mac queue, review PR and green CI, enable approved branch, test real readback, then approve recurring operation separately.

## Provider inventory and next migrations
| Provider | Existing entry point or candidate | Required gate |
| --- | --- | --- |
| CDS ERA5/ERA5-Land | scripts/geo07_cds.py; scripts/era5_700_sondeo.py; new copernicus_native.py | Real authenticated readback + semantic decoding |
| NASA Earthdata (VIIRS/MODIS) | inventory actual SAT adapters and authorized Earthdata credentials | Granule checksum, geolocation, QA mask, coverage |
| EUMETSAT MTG LI/FCI | scripts/geo_obs_li_acquire.py; scripts/geo_obs_li_hourly.py | Recurrent restoration; FCI product/time/parallax |
| AEMET | inspect current station/radar/avisos collectors and credentials | Native observations and interval/timezone support |
| XEMA | scripts/alp_xema.py; scripts/alp_xema_station_profile.py | Station metadata, missing intervals and QC |
| Météo-France | src/meteo_france_obs.py; scripts/probe_meteofrance.py | Licence, station identity, native time support |
| Copernicus Marine | scripts/geo_obs_cmems_catalogue_probe.py; scripts/geo_obs_cmems_sst_probe.py | Native SST/wave/sea level coverage and readback |
| CDSE Sentinel | scripts/geo_obs_s3_preflight.py; scripts/geo_obs_sar_acquisition_probe.py | Native scene, calibration, mask and orbit |
| IGN/IDEIB/IGME | historical acquisition kit outside repo | Actual orthophoto dates, CRS, original data and coverage |

Do not infer any credentials or production availability from the presence of files. Next: inventory each adapter's actual invocation and credentials, implement same receipt contract and private restore, independent authenticated smoke for each, then separate recurrent activation. The registry is a migration inventory, not evidence that these services are active.
