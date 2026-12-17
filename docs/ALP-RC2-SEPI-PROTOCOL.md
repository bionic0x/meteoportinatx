# RC2-E — Prospective verification protocol (pre-registration draft)

Freeze before collection. No existing results are relabeled prospectively.
Separate physical diagnostics (T, Td, Tw, wind), operator declarations
(dated daily plans), observed operations (explicit actual intervals)
and outcomes (measured snowpack/production). Unknown is never negative.

Study design: Masella and La Molina; UTC hourly for meteorology and
explicit operator interval for operations. Register each station ID,
coordinates, elevation, sensor height, instrument, maintenance,
quality flag, sampling interval and independent source. Candidate
sources: Meteocat XEMA/EMA, AEMET, Météo-France and operator sensors;
no verified access, availability or equivalence assumed. Use matching
UTC valid times, no nearest-time substitution without preregistered
tolerance; separate station observations from model-derived data.
Never use a daily opening plan as observed hourly status. No unrecorded
manual labels, no inferred wind-stop cause, no closure from absence.

Targets: T and Tw (degrees C), wind speed/gust (m/s), binary piste/lift
opening and explicit wind-stop. Tw computed only with reviewed
temperature/humidity/pressure method; distinguish calculated and measured.
Baseline: raw NWP station forecast and fixed -6.5 C/km for temperature;
persistence for explicit opening labels when past observation exists.
Compare on identical samples; retain source and model cycle; horizons
0–24, 24–72, 72–120, 120–240 h separately. Predefine event blocks as
meteorological episodes with no overlap. Do not treat adjacent piste-hours
or ensemble members as independent events.

Training/holdout: first complete winter is exploratory; reserve a
later full winter (or prospectively preregistered independent events)
for evaluation. No retuning on holdout. Report missingness by model,
station, altitude, lead and weather regime. Meteorology: bias, MAE, RMSE,
paired baseline delta and event-block bootstrap intervals. Binary:
contingency, sensitivity, specificity; probabilities only if emitted
prospectively, with Brier score and reliability, compared to baseline.
Report label coverage and uncertainty. Require adequate independent
event counts and two outcome classes before declaring skill; no invented
numeric acceptance criterion before observing feasibility and power.

Existing alp_validation.py implements local receipt and exact binary
pairing, not this full protocol. No station feed, continuous observation
archive, verified pairs, power analysis, or calibrated model yet.
Operational release gate remains false. Freeze final station inventory,
QC and statistical analysis plan before starting the campaign.
