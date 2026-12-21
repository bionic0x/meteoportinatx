# DATA-NATIVE-03: station originals

AEMET OpenData: two configured station IDs (B908X, B954), current conventional observations or daily climatology 1 September–15 October 2025 (Alice). Endpoint from official OpenData API: https://opendata.aemet.es/dist/. Preserve observations and metadata bytes privately; no token or ephemeral envelope URL in receipt; fixed HTTPS hosts and no redirect. Daily observations do not recover the ten-minute 2025 observations or confirm the historical 1977 station. Time support and precipitation definition require review.

Météo-France: reuse existing DPObs v2 station selection and recent observation validation in src/meteo_france_obs.py. Archive original station CSV and per-station GeoJSON. No inference of daily precipitation, snow depth or station QC from an HTTP success. Individual failures remain UNKNOWN.

PR offline tests have no keys. The authenticated capture is limited to release/0.8.0-dev and the agreed Drive root, gated by DATA_NATIVE_ARCHIVE=activo; no schedule or main changes. A real archive receipt is mandatory before enabling a recurring collector. No native observation claims until independent readback and semantic checks. Raw provider bytes are private; only receipt summary is in Actions artifacts. AEMET and MF credentials are existing names, not assumed present. No automatic retries or concurrent station queries.
