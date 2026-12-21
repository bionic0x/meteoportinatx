# ATL24.003 and EUMDAC 4.0 candidate, 20 December 2026

Research only, no production or authenticated provider request. Public catalogue
copies supplied by owner: 83 ATL24 and 7 LI products. Separate #665 parser
correction. The 2020-01-24 RGT 0435 cycle 06 granule is a first candidate
based on declared footprint and relative reported size (unit not specified).
NASA Harmony now supports ATL24.003 spatial and variable subsetting: https://nsidc.org/data/user-resources/data-announcements/user-notice-variable-subsetting-now-available-select-atlasicesat-2-data-sets .
Use https://nsidc.org/data/atl24/versions/3 and Earthdata Login; no credentials
in CI, Git or chat. Direct protected HDF5 URL only from CMR. Auth not verified.

Native photon reader: six groundtrack groups; class_ph 40 (bottom), 41 (surface)
not counted as bottom; lat_ph/lon_ph, confidence, delta_time, index_ph, ortho_h,
surface_h, sigma_thu and sigma_tvu. Source: https://nsidc.org/data/documentation/atlasicesat-2-l3a-along-track-coastal-and-nearshore-bathymetry-version-3-user-guide .
No confidence threshold calibrated; retain confidence and uncertainty, reject
nonfinite/fill or implausible values with broad engineering limits. Missing
beam is not zero photons. Source filename and local SHA are gates, not provider
authentication or internal version attestation; Harmony outputs require separate
schema validation. HDF5 local only, 256 MiB file limit, 10M rows/beam, 200k local
accepted rows, chunked read, hard links and no virtual/external data. No implicit
depth datum conversion, resampling, actual time conversion or claim of
independent measurements. Preserve native delta_time, don't equate EGM08
orthometric height or surface_h - ortho_h with LAT. Need IHM transform,
independent wet mask and uncertainty propagation before EMODnet comparison.

EUMDAC 4.0.0 requires Python >=3.11. Official release:
https://gitlab.eumetsat.int/eumetlab/data-services/eumdac/-/releases/4.0.0 .
PyPI wheel SHA256 pinned from https://pypi.org/project/eumdac/4.0.0/ .
Package install, pip check and CLI help only; transitive packages not locked,
no security certification, no provider connection, no OAuth2 login, no
authenticated request or native product decoding. Actual auth requires owner
local EUMETSAT account; EUMDAC_USER/PW supported by official release, never
log values. No fallback to v1. LI 0691 native product body/trailer and manifest
required before diagnosing flash counts; catalogue points [0,0] not flash
locations. FCI scan/pixel quality and hourly MTG SST actual acquisitions remain
pending. Alice replay and ALP validation only after real field acquisition.
