# ALP-09 — Validation and release / Validación y publicación

## Scope and evidence
ALP-07 browser run 50007566164 passed on desktop and mobile.
ALP-08 general CI was still running when inspected. Operator capture
50009022063 again returned not_parsed for both domains. HTTP success
is not data success. No actual operational labels or prospective pairs.
No new release of MeteoPortinatx, no deployment, no update to global
RELEASE_STATUS.json.

## Private archive
Use an explicitly provisioned persistent path outside Git. Store original
bytes by SHA-256, with atomic no-replacement hard-link creation and
verification. Run archive and verify against local copies of original
artifacts before their expiration. This is not a storage service; the
Actions audit only exercises temporary runner storage, and its receipt
is not proof of durable retention. No raw operator HTML is uploaded to
a public release by this workflow. Respect licenses and access terms.
Restore on a separately provisioned store and compare hashes; no claim
of restore success until actually performed. A local owner can delete
or recreate the store; no external timestamp, notarization or signatures.

## Prospective contract
Aligns conceptually with FORECAST-LEDGER-P0 and NWP-05: capture clock is
not the provider model run; forecasts issued or captured after validity
starts are HINDCAST. Exact asset, target, episode, UTC window required.
Explicit operator label with original evidence hash; an unparsed part,
daily opening plan without observation timing, absence or weather alone
cannot be used as closure. Wind-stop requires explicit cause or explicit
absence of that cause. Duplicate/ambiguous labels excluded; count
independent events separately. Score is exploratory binary contingency,
not a calibrated probability. The code does not authenticate operator
labels; the caller must review original evidence and chronology.
Do not score different models together as if independent: use separate
runs by model and target. No retrospective promotion to prospective.
This pilot does not alter forecast_ledger.py, SEPI seasonal protocol
or NWP model weights; these targets are outside the current ledger schema.
Actual prospective feed adapter, paired baseline, holdout seasons and
uncertainty estimates remain required for scientific claims.

## Gates
Historical lab bundle and browser regression: verified for ALP-07.
Operational feed: blocked. Persistent archive + independent restore:
not provisioned. Verified topology/return: missing. Measured snowpack,
hydraulic production, certified wind limits and stop causes: missing.
Prospective labels and skill: zero demonstrated. Operational release:
blocked. The workflow emits explicit false gates and does not deploy.

## Reproduction
    python scripts/alp_validation.py archive --root "$HOME/alp-private" path/to/artifact.zip
    python scripts/alp_validation.py verify --root "$HOME/alp-private"
    python scripts/alp_validation.py forecast --root "$HOME/alp-private" --record forecast.json --evidence original.json
    python scripts/alp_validation.py observation --root "$HOME/alp-private" --record observation.json --evidence original.json

Seven unit tests use synthetic examples. Scoring is a library function,
not wired to operational NWP. No prediction of actual open/closed state
is emitted by ALP-05/06. Before any release: repair source parsing,
durably preserve original OSM/DEM/forecast artifacts, review joins, collect
actual observations, then validate in a preregistered prospective campaign.
