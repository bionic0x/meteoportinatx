# ALP RC4 · XEMA pressure-reference fail-closed gate

19 December 2026. Cross-review of RC4 and station-aligned pilot #389:
scripts/alp_rc4.py previously constructed observed wet-bulb targets whenever
T/RH/P had two V half-hour labels. XEMA metadata variable 34 confirms hPa,
not the instrumental reference. The frozen Vielha/Lac Redon hydrostatic
diagnostic (#363) supports a local-pressure hypothesis, not metrological
certification. Do not equate finite values or a plausible pressure closure
with reference verification.

Change: observations() returns mature, unique temperature hourly targets
independently of RH/P metadata, with T32 units checked. The observed Tw
target is blocked, counted explicitly and never replaced with zero.
The matching receipt and scoring report state pressure_reference_verified
false and BLOCKED_PRESSURE_REFERENCE_UNVERIFIED. metrics() rejects even
legacy input containing observed Tw pairs rather than silently presenting
their scores. No boolean override, no command-line bypass. The low-level
window_metrics helper remains a synthetic mathematical test of a contingency
table; it is not called by the blocked scoring pipeline.

Forecast-side Tw diagnostics remain unchanged. Preserve source observation
bytes; do not destroy historical evidence or claim old scores have been
revalidated. Review any existing RC4 Tw results under this constraint.
Reopening requires authoritative documentation of the raw pressure reference
for the exact instrument and period, followed by a separately reviewed
implementation and observation semantics/uncertainty assessment.
Derived Tw from averaged T/RH/P would itself be an approximation, not an
instrumental wet-bulb measurement. Do not claim production from thresholds.

No acquisition, schedule, permission, operational publication, H9/H10
or model weights changed. Synthetic tests include pressure-like numeric
values, temperature-only metadata and legacy Tw pairs. CI pending.
