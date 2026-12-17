# ALP-08 — Ski economics / Economía de esquí

ALP-07 browser run 50007566164 and regression 50007565933 passed.
Preview artifact 17094626226, digest SHA-256 ZIP
98b65a0288f6459ce5c6d756be792de23233d94263beaec606de139fde8678b9.
Desktop/mobile, language, filters, wind and failed fetch tests passed.
No manual visual audit or production deployment.

Tariff register: datos/alp/tariffs-20261217.json. Published snapshots,
not live quotes. Missing or older prices remain null. Trio shared
entitlement is not a physically connected ski area. Skizam tiers,
reciprocity and Feiners blackout dates require explicit verification;
no automatic discounts or assumed free days. Grandvalira is date quoted.

The CLI compares identical dates for two purchase alternatives, including
an explicitly supplied fixed pass/pack cost, per-visit ticket prices,
eligibility and surcharges, fuel, tolls and parking. False eligibility
adds full daily ticket; null eligibility makes comparison unknown.
Costs are not per person for shared transport unless caller apportions.
Distance is round-trip supplied by caller, not a navigation result.
Available km-days are the sum of daily available domain lengths, not
distance actually skied or lift-accessible unique runs. No assumption
that all declared km are open. Cost per km-day is null when missing,
or denominator zero. No weather or opening forecasts used.
No financial recommendation; scenarios only.

Usage: python scripts/alp_economics.py plan.json
Input example:
{"pass_cost_eur":90,"visits":[{"date":"2027-01-04","ticket_eur":57,
"pass_eligible":true,"pass_surcharge_eur":0,"roundtrip_km":100,
"litres_per_100km":6,"fuel_eur_l":1.5,"tolls_eur":0,"parking_eur":0,
"available_km":50,"nominal_km":145,"availability_basis":"hypothesis"}]}

Seven Python unit tests, discovered by existing CI. UI integration and
actual date-specific entitlement/quotes remain pending. Next ALP-09:
prospective verification, durable evidence and release gates.
