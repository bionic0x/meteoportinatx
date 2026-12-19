# ALP RC4 · Cold-pool shadow preregistration

Status: code contract only; no prospective station capture, no skill, no promotion.
The existing RC4 frozen 18 December pilot remains unchanged. It contains raw,
fixed-lapse and vertical variants, not the station-scale forecast wind and TPI
provenance required here. Do not retrofit this candidate onto that campaign.

Primary M2: existing GEO-05 cooling kernel with a=1 K/100 m negative TPI;
a=2 is sensitivity only. Both fixed before evaluation, not optimized from the
XEMA autumn inventory. Night from existing solar geometry; forecast local
wind factors 1 below 3 m/s, 0.5 below 6, 0 otherwise. No assumed calm or
substitution of station observations for forecast wind. Unknown wind,
terrain or vertical support yields UNKNOWN, not neutral correction. A future
capture must freeze same-cycle valid endpoints, terrain and forecast wind
provenance, configuration hash and original publication receipt before
validity. The helper does not attest those source bytes itself. Temperature
uses the same two-endpoint hourly mean approximation as RC4; Tw sensitivity
requires valid model pressure and dew point, caps dew point at adjusted T.
The XEMA pressure reference remains unverified, so no observational Tw scoring.

Evaluation gates: independently verified publication before valid_from;
48h observation maturity; exact common support across raw/fixed/vertical/M2;
separate by station, model, cycle and lead; report coverage, MAE, RMSE and
bias, uncertainty clustered by independent episode/cycle. No coefficient
selection on evaluation period; report a=2 separately, not best-of choice.
Use future independent seasons/regimes for promotion. No effect on H10,
production, acquisition schedules or snowmaking availability.
