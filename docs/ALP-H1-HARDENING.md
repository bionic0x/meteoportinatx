# ALP-H1 — Hardening 2026-12-17

Masella root cause: artifact 17095505118 raw masella.html contains
document title INFO NEU MASELLA followed by the date, without the
phrase expected by the parser. Corrected dated heading, rejected
empty/implausible metric sets, report-day check Europe/Madrid.
Replay and fresh fetch run 50010310580 succeeded: 8 pistes, 12 km,
3 lifts, depth 20–30 cm, Jet transport only. FGC still not_parsed.
Daily declarations are not timestamped live labels. FGC public shell
contains a Spotlio station identifier, but no verified public data
feed; do not treat placeholders or stale third-party reports as zero.

Overpass run 50009022039 failed HTTP 502 after existing retry policy
(20/60/120 s). Subsequent run 50010310596 passed. Do not mask failures
or overwrite old capture with a fresh one. Pin original input hashes.
Nine original ZIPs independently downloaded, ZIP CRC and SHA-256
verified; combined backup ALP-evidence-20261217.zip
SHA256 8a3c2c16d764456c0c079d4fdf4fcccaba5c608ec73c478d05854f1c035904b9.
Personal library backup, not public GitHub release. Original DEM tile
and upstream NWP raw responses not included. Runner artifacts still
expire; automated restore from persistent store not implemented.

Crosswalk audit, original 37 geometry profiles:
| official ID | OSM candidate | projected m | declared m |
|---|---|---:|---:|
| masella:cinta | way/259992829 (CT La Cinta) | 122.5 | 130 |
| masella:tgv | way/47976028 (TSD TGV Masella) | 1516.7 | 1510 |
| masella:freestyle | way/259995397 (TCD Freestyle) | 110.9 | 110 |
| la-molina:alabau | way/47853350 (TSD Alabaus) | 1320.0 | 1315 |

Cadí-Moixeró aggregate: way/47853184 (2782.1 m) and way/589088066
(1042.6 m) share a boundary coordinate, combined horizontal projected
length 3824.7 m vs declared 3781 m. No cable length equivalence claimed.
Previous unique exact match represented only one candidate section.
Add explicit ID-scoped aliases; preserve type constraints and ambiguity.
Do not publish an operational graph. Old wind/dashboard artifacts use
the previous 29/33 exact-match crosswalk; do not relabel them.
New capture/replay required before updating dashboard.

Remaining P0: FGC licensed/public feed, durable runner replay, complete
CI on final commit, audit of all algorithms (not completed). No merge,
deployment, calibrated skill or automatic operating decisions.
