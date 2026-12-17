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

## H5 follow-up: 17 December 2026

Verified run 50022776726 (artifact 17101057425; SHA256 ZIP
0db0acb6741d9ed365f01ab7cb7df33243b642f738832d83403446768311c90e):
GFS 00Z: 95 Masella + 60 La Molina candidates, nine complete blocks;
IFS vertical: zero valid piste-hours; missing 800 and 750 hPa levels
and 1500 m bracket gate. Do not loosen the gate to produce an answer.
IFS ENS 51 and GEFS 31 members support nine blocks at all four points.
Extended DEM run 50022776630 restored all 192 horizon profiles.

Keep existing block-only metrics for backwards compatibility. Add a
separate four-hour start-in-block metric with 27 consecutive known
hourly samples (24 possible start slots + 3 following slots). Unknown
when coverage insufficient; last block always unknown for this metric.
Ensemble denominator separately counts members with 27 known samples.
No cross-model pooling. Also verify the exact indexed NWP receipt of
each profile, including actual download time and issue/capture identity,
before applying the existing freshness gate. This prevents a derived
profile from an unrelated capture being silently mixed with ensembles.
