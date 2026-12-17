# ALP-H4 — Vertical microclimate pilot

H3 workflow 50015249794 passed: 192 profiles, 5255 samples, 192 complete
Sx profiles, 129 complete 5 km horizons and radiation profiles at all
three dates. 63 incomplete profiles remain incomplete; do not impute
shade. H3 final regression passed. Artifact 17097657541, SHA-256 ZIP
f27529fe427066eb19e837c14dc3ffde4a2374a2d9f90d467d708f973788a3a8.

H4 reads existing frozen NWP records via the NWP release recovery
protocol, not reconstructed historical requests. Select the most recent
verified initialization per model within retrieved captures. Exact
capture index hashes, profile record/point identity and terrain lineage
checked. Separate per-model cycles; no pooled probability. A capture
time is not a forecast initialization or an observation. Only future
hours relative to the original capture are included (up to 10 days).
This is a replay, not an up-to-date forecast.

For each resort's coarse NWP column, discard levels below model
surface even if surface T/Td missing. Interpolate T, Td and log pressure
between valid levels up to 1500 m apart. No extrapolation above/below,
no constant-lapse substitution. Retain inversion (positive gradient).
Pressure-level Td from RH; surface dew or RH. Tw reuses weather_core.
Validate units, UTC axes and monotonic pressure. Missing data null.
NWP geopotential heights are treated as approximate geometric heights
for this experimental coupling; no geoid refinement or local air density
calibration. 50 m altitude grid brackets each candidate piste DEM range.
Worst sampled band Tw over entire bracketing range; consecutive >=4 h
at Tw <= -2/-4 C is an experimental meteorological window, not a
machine operating threshold or guarantee for every actual point.
No local wind, precipitation phase, snowline or cold-pool correction
inferred. No comparison to observations or fixed lapse baseline yet.
Sample grid and max gap are explicitly chosen experimental parameters.

Archive recovery workflow reads latest three captures Dec15–17 2026.
If no verified profiles are recovered, it fails explicitly. Output is
a hashed historical research artifact, not wired to live dashboard.
Seven tests. No production deployment or change to NWP weights.
Next: investigate missing horizons with extended DEM, assess reference
lapse baseline, validate local cold pools with stations, then integrate
current verified multi-model cycles and compare across models.
