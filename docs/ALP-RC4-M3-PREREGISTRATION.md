# ALP RC4 · M3 valley-scale shadow preregistration
M3 is a new future-only hypothesis motivated by the deterministic terrain
diagnostic (#390), not selected using forecast errors. Primary M2 remains
the frozen 1 km TPI kernel, coefficient 1 K/100 m. M3 substitutes the
existing 5 km TPI descriptor, at the same coefficient and solar/wind
gates. It is an alternative, never added to M2. The 3 km descriptor
remains diagnostic; do not select a scale using future evaluation errors.
M3 is a static topographic sensitivity, not a drainage or cold-air
transport model. In Das the nominal calm/night sensitivity is about
1.35 K, not an observed cooling or a forecast.

The offline assembly uses the same raw forecast bytes, same station,
same cycle, same two hourly endpoints, same explicit terrain/Sx review
receipt and same existing vertical column QC for all variants. Require
exact report and review digests; 4489 nested-cell checks, station
coordinates and reviewed values must agree. Review must precede capture.
The receipt's reviewer identity and publication must be independently
attested outside this module; it never creates or approves a review.
The 50m altitude flag is the existing proposed audit trigger, not
calibration. No retrospective insertion into the 18 December pilot.
M2 original code and configuration hash unchanged. M2 strong sensitivity
stays separately reported; M3 uses coefficient 1 only as the primary
comparison (nested kernel output retains its sensitivity for audit).

Evaluate raw/fixed/vertical/M2/M3 only on exact common T support; compare
model-only raw/vertical/M2/M3 wet bulb on common valid pressure/dewpoint
support. Report missing support explicitly. No observed Tw scoring until
pressure reference and interval semantics verified. Independent publish
receipt before valid_from and 48h maturity required. Report by model,
station, cycle and lead; cluster uncertainty by independent episodes.
No skill or operational promotion, provider call, schedule or H10 change.
