# ALP-05 — Conditional opening diagnostic

ALP-04 replay run 50005247046 and regression 50005246852 succeeded.
51 mapped guns, 11 candidate ways with controlled associations, 18 unallocated.
Known-hours water: conservative 0, central 0, favorable 305.28 m3.
Each scenario has 102 missing gun-hours; total water is unknown.
15 complete favorable first layers; not synchronized snowpack.
Artifact 17093606482 (ZIP SHA-256
7deea97ade975410d538a824f2dda513ce9fe7def0cd36f397bc2302770b350b).
The archived forecast was issued 2026-12-01T15:09Z, not current.

ALP-05 joins candidate ways with scenario context only. A hypothetical
minimum depth threshold of 30 cm is an explicit test parameter, not a
recommended minimum, safety standard or operator rule. The replay target
is 2026-12-05T14:00Z (last hourly timestamp of the archived forecast).
A conditional diagnostic requires a reviewed geometry, complete segment
inventory, same-time depth for every segment, and an explicit depth basis
(measured or modeled total pack). It uses the weakest segment rather than
a mean. Inputs are caller supplied, not authenticated. No conversion of
potential water into piste depth. No natural snow or existing pack data
yet; all real candidate ways should remain unknown in this replay.
Separate continuity/lift/return review fields do not authorize any route.
No opening probability, operator state, or safe-return claim is generated.

The second ALP-03 capture (50005246945) again returned not_parsed for both
operators. No labels available for validation. Next: repair ingestion,
archive evidence durably, obtain measured snowpack/area and reviewed
network, calibrate against actual opening records using frozen forecasts.
Artifacts expire; no production deployment or automatic route decisions.
