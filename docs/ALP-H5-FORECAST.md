# H5 — Ten-day experimental outlook

H4 run 50016922533 stopped correctly: merging three independently
archived captures preserved the earlier same-cycle file but also
retained later indices with different hashes. No H4 forecast was
produced. Recover exactly one latest complete release capture into
an empty directory; do not weaken index checks. This sacrifices older
model coverage rather than mixing conflicting versions. Archive recovery
and H4/H5 execute together; no retrospective data requests.

H5 constructs 240 exact hourly slots starting at the next UTC full hour
of execution, ten rolling 24-hour blocks (not local calendar days).
Profile summaries use worst sampled altitude-band Tw from H4. Full
24-hour coverage required for per-block threshold labels. Missing
hours remain unknown. Four-hour runs are evaluated within each block
only; a run crossing the boundary may not appear in either block.

Separate ensemble point layer uses verified operational ensemble cycles
from the same capture index, with archived psychrometric Tw and stated
pressure method. No pooling of members/models. At least 10 members
with all 24 hours known to display a fraction of members with a
four-hour window at Tw <= -2/-4 C; denominator and expected members
(temperature series present) explicit. This is not a calibrated
probability, not a local piste forecast, and does not infer actual
snowmaking or opening. Profiles and ensemble points differ in spatial
resolution. No wind/precipitation phase correction or 3D rendering yet.

Issue <= capture <= download <= generation for ensembles; issue age
<=36 h and download age <=12 h. Profiles use H4 capture and issue
timestamps; no actual observations. All times UTC. New output is not
deployed to public dashboard. DEM horizon gaps and lapse baseline
comparison remain open; no new scientific skill claims.
