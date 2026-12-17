# ALP-06 — Wind sensitivity / Sensibilidad al viento

ALP-05 replay 50006122468 returned 155 unknown physical diagnostics,
zero opening declarations and no operational graph. Regression pending
at inspection. No calibrated opening predictions.

ALP-06 uses the archived 37 aerialway geometry profiles, same original
OSM capture crosswalk, and 16 directions x 4 hypothetical uniform gusts
(40, 60, 80, 100 km/h). Hash gate requires both to refer to same capture.
For each nonzero segment: |along|=V|cos(theta)|; |cross|=V|sin(theta)|.
Report maxima and length-weighted absolute crosswind, axial circular mean
and strength. Max components can occur at different segments.
Grid north (EPSG:32631), not true north: actual meteorological directions
must first be transformed to local grid bearing. Surface heights are not
cable heights. No wind at cable level, shear, icing, turbulence, certified
wind limits, actual terrain speedup or closures inferred. OSM matches
are candidates only; unreviewed gondola sections not assigned automatically.

No numerical cutoffs by lift technology: operator manuals and documented
installation-specific limits required. Gusts chosen as sensitivity scenarios,
not closure thresholds. Terrain Sx absent in initial ALP-02c profiles,
so terrain multiplier remains null; do not assume 1 is measured.
Future: compute Sx over full DEM, true-to-grid correction, ingest time-aligned
gust forecasts and observations, validate operator stops (including reasons),
then estimate conditional closure risk. No safety or route advice.

Replay: python scripts/alp_wind.py --terrain terrain.json --crosswalk crosswalk.json --out wind.json
Artifacts expire after 30 days; not permanent evidence or deployment.
