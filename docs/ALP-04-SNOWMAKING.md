# ALP-04 — Snowmaking coupling / Acoplamiento de innivación

Reuses GEO-05 E3 hourly per-gun forecast and E4 scenario parameters,
the existing OSM candidate associations, and ALP-02c terrain profiles.
The replay uses the archived 2026-12-01T15:09+00:00 forecast, not current
weather, and terrain artifact from run 49999326529. Inputs hashed.

Only mapped Masella assets; no fleet extrapolation, no La Molina production
claim. Controlled associations are unverified candidates; ambiguous or
missing topology IDs are kept in UNALLOCATED, never assigned twice.
Per-hour machine-limited water potential uses both Tw and wind; missing
values remain unknown. Unknown hydraulic limit: outputs are not deliverable
water volumes. No piste area, no piste-wide depth, no opening forecast.

Per-gun first fully bounded positive-production window only; retention at
24/48/72h after that gun's window uses existing E4 conservation with its
gun-specific radiation index. Missing weather or radiation invalidates
affected horizon. Distinct start times must not be summed as a synchronized
snowpack. E4 rounding and assumed influence area apply. No natural snow or
initial existing pack, no validation against metered production.

ALP-03 correction: workflow 49999969708 succeeded in fetching but both
records were not_parsed. A green capture is not a successful parser.
Do not use these records as observations or training labels.

Workflow is experimental, archives expire in 30 days. No deployment.
Next: durable evidence, parser repair and actual operator telemetry,
hydraulic network/area inventory, then prospective validation.
