# ALP · IFS Open Data 0.1°: pressure index pilot

Official ECMWF documentation checked 19 December 2026:
- https://www.ecmwf.int/en/forecasts/datasets/open-data
- https://confluence.ecmwf.int/spaces/DAC/pages/738041087/ECMWF+open+data+what+s+new+at+0.1
- https://confluence.ecmwf.int/spaces/DAC/pages/738041084/ECMWF+open+data+file+naming+and+formats
- https://www.ecmwf.int/en/forecasts/datasets/set-i
- https://www.ecmwf.int/en/forecasts/accessing-forecasts/service-agreements

From 20 October 2026 the free IFS tier also offers 0.1° grid spacing,
about two hours later than 0.25°, with separate surface/pressure files
and additional fields. Both tiers derive from the same underlying IFS
forecast. Finer horizontal spacing is not proof of extra pressure levels.
The full Set I lists 800 hPa and model-level data. Its data licence is
open, but delivery can involve volume/service charges; no service has
been ordered and no access entitlement is assumed.

Pilot: compare the exact 18 December 06 UTC run, +9/+12 h, with the
frozen 0.25° indexes (artifact 17306374615). Fetch only two public 0.1°
pressure index URLs with the documented -pl suffix. Each response is
bounded to 2 MiB; no GRIB bytes, no retries, stop after HTTP 429.
A 404 or parsing failure is UNKNOWN, not proof that levels are absent.
Compare candidate levels where T, at least one humidity field and at
least one geopotential/height field occur together. This is intentionally
less restrictive than requiring both alternative representations.
Record exact index bytes, SHA-256, cycle/lead and field inventory.
Do not declare a field usable before decoding its units, grid and values.

No credentials, subscription, new schedule, operational model promotion
or adjustment of MAX_GAP=1500 m. PR workflow is a limited metadata pilot;
a successful job does not imply both indexes were found. If the frozen
run has expired, preserve UNKNOWN and design a separate paired new-cycle
pilot, not a mismatched comparison. The index comparison is not a
meteorological replay; even an available 800 hPa level would require
verified GRIB extraction and paired evaluation before integration.
