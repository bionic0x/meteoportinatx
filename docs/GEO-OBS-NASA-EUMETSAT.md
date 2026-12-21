# Research catalogue inventory, 20 December 2026

Scope: release/0.8.0-dev only, no production or ledger promotion. ATL24.003
(https://nsidc.org/data/atl24/versions/3, DOI 10.5067/ATLAS/ATL24.003) supplies along-track refraction-corrected coastal bathymetry. CMR API: https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html. Fixed local bounds 1.42,39.06,1.64,39.22, WGS84. One metadata page up to 100 candidates, no automatic pagination; incomplete inventory is explicitly partial. A granule footprint is not proof of bathymetric photons. No local DNS access during initial investigation; no real response validated. Request receipt preserves original response bytes even when parsing fails.

EUMETSAT indexed catalogue: https://api.eumetsat.int/data/browse/collections?format=html.
Collections 0662/0665 FCI L1c; 0691 LI flashes; 0687 LI flash area; 0686 detection proxy; 0681 cloud top; 0412 SLSTR L2 SST; 0694 FCI L3 SST. Exact EO:EUM:DAT: prefix. Use API v2 only, bounded explicit <=6 hour sensing window and <=100 metadata candidates. No claim of local pixel coverage; geostationary metadata is full disk, SLSTR footprint filtering intentionally deferred until contract verified. Response schema candidate, offline synthetic tests only. No fallback to v1.

Usage:
    python scripts/geo_obs_satellite_catalogue.py nasa --plan
    python scripts/geo_obs_satellite_catalogue.py nasa --out /private/nasa-atl24
    python scripts/geo_obs_satellite_catalogue.py eumetsat --collection 0691 --start 2026-12-20T12:00:00Z --end 2026-12-20T13:00:00Z --out /private/eum-li

Local only, one HTTPS metadata request, no redirect/retry, 20-second socket timeout (not a hard total wall time), 8 MiB accepted response cap. No fields, no auth, no permissions implied, no secrets. Do not copy private raw receipts into Git. CI is offline only. Current docs: https://user.eumetsat.int/services/data-delivery/eumetsat-data-access and https://gitlab.eumetsat.int/eumetlab/data-services/eumdac/-/releases/4.0.0. EUMDAC 4.0.0 is a candidate for OAuth2; v1 endpoint retirement after January 2027. Actual installed package/interface, account entitlement and provider authentication still need verification. Use official Earthdata Login and EUMETSAT registration locally, never credentials in chat/CI/Git.

Next gates:
- Verify actual CMR response schema and all pages (bounded requests), preserve each original and concept/revision identity.
- Obtain authorised ATL24 HDF5 subset with official v003 schema, local photon/track geometry, classifications, uncertainty and temporal support. Do not infer LAT depth from instantaneous depth or orthometric heights. Confirm vertical transformation IHM SRVH, compare co-located points with EMODnet and withhold interpolation until independent cross-track validation.
- Verify actual EUMDAC v4 contract in an isolated offline package test, then private auth and bounded selective file/chunk acquisition with licence records. FCI quality/navigation and scan timestamps; LI event/flash/area distinction, no zero from missing data; SLSTR GHRSST quality/land/cloud flags, observation time, skin SST not bulk SST. MTG SST L3 is sub-skin, not SLSTR L2. FCI/LI are complementary not independent.
- Preserve exact original receipts, restore privately, no operational GO until observed coverage and validation.

## Owner-provided response correction
83/83 UMM-G granules in the supplied Markdown copy, all exact collection C4312123631-NSIDC_CPRD and V003 EntryTitle. ProducerGranuleId verifies ATL24 version independently of the title; do not assume CollectionReference.ShortName/Version. EUMETSAT 7/7 LI products, strict query and parent identifiers, overlap (not strict containment) of requested interval, actual sensing interval and publication lag. The first and last cycles cross the request boundaries. Catalogue geometry [0,0] is not flash position. Catalogue product size units are not attested by these responses. These are owner-provided rendered copies, not captured HTTP originals. No raw files in Git. Neither proves authenticated field access. 
