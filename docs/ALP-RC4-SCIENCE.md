# RC4 — scientific validation pilot

RC3 merged #226; scientific readiness still false. RC4-A/B/C first
research increment: four XEMA stations, including ZD la Tosa d'Alp
(2478 m, 42.32213, 1.89716) in the ALP domain. Official registry:
https://www.meteo.cat/observacions/llistat-xema. DP, Z3, Z9 remain
contrast stations, not interchangeable with ski pistes.

Capture currently advertised single runs of IFS025, GFS025 and ICON-EU using
explicit run request, unadjusted grid elevation and point coordinates.
Source https://open-meteo.com/en/docs/single-runs-api. Keep exact bytes,
metadata, SHA256, cycle, acquisition and derived values. Explicit request
is not provider-attested cycle. Noncommercial research, attribution
Open-Meteo CC BY 4.0, ECMWF and NOAA/NCEP. Pilot Actions artifact only
contains these public-source station responses, not private NWP archive,
credentials or operator datasets. No scheduled private pipeline change.
ICON-EU uses Open-Meteo model `icon_eu` with the advertised metadata
component `dwd_icon_eu`; attribution also includes DWD. This adds an
experimental candidate only: an explicit requested cycle is not a
provider attestation, and successful capture is not observed skill.
For scoring require independently verified receipt hash and publication
timestamp before the first valid interval; do not reconstruct past runs.

Observation source https://www.meteo.cat/wpweb/serveis/dades-obertes/.
Separate targeted seven-day captures per station for T (32), RH (33),
P (34); validate metadata names/units; retain original raw source and
combined rows. Only unique explicit V, SH intervals, UTC start labels,
two complete half-hours and 48h maturity. T provisional or omitted QC
excluded. No standard-pressure fallback for observed Tw. Computed Tw
from each interval mean T/RH/P is a proxy, not a measured Tw mean.
Forecast comparison approximates hourly means from endpoint averages;
not exact temporal integration. T compares raw model, -6.5 C/km fixed
gradient, and existing H4 vertical interpolation on the common sample.
Tw compares raw and H4, not a fixed-gradient humidity hypothesis.
No extrapolation below terrain, no filling missing levels. 30km
returned-grid tolerance is an experimental maximum, not equivalence
to sensor location; no local inversion correction fitted. Score by
model/station/variable/lead, no pooling; bias MAE RMSE only. No
independent events, calibration or skill claims. The 48h lag is a
minimum, not guarantee of QC. Pairing is offline using immutable
artifact plus later obs; acquisition smoke cannot generate mature
pairs for newly frozen forecasts. Verify station sensor heights and
metadata history before preregistering the campaign.

RC4-D pending: SWE state and density independently, rain/snow
partition uncertainty, mass balance, cold content and melt, measured
natural snow depth vs piste snowmaking distinct. Require observed
SWE/density or leave initial mass unknown; do not tune against only
three days. RC4-E pending: operator-date-specific availability ledger
and explicit entitlement by visit; price and open terrain not current
by default. RC4-F pending: independent NEXUS room, screenshots,
keyboard/screen-reader, accessibility, performance traces and security
review. No autonomous agents deployed. Do not equate synthetic unit
tests or successful acquisition with forecast quality.

## First real capture and window extension

Workflow 50083750457 passed; original artifact 17128863196
SHA256 23b1f78f234ed35a7a8afc3e9cc4a986dfff4e8d36fa319435a490789ef41acf.
Artifact creation/update 2026-12-17T15:06:06Z, forecast receipt SHA256
28c736e1844e1a9515c6477a86a6963239b187047ec80a9a80f73d5a57067339.
Outer archive CRC and all eight raw station-response hashes checked
independently. IFS025 explicit 06Z run produced 71 hourly period
means per variable at all four points; common complete T and Tw
variants only at Z3 and Z9 (71 per variable each). DP returned
cell elevation 2061m, ZD 1201m. GFS025 returned all-null surface
variables with units undefined, despite some pressure fields. Do
not relax the gates. XEMA 2986 rows, 2941 omitted QC, 45 T, zero V
for targeted variables; zero mature targets. No calibration.

For C, add four-hour contingency metrics at -2 and -4 C on exactly
four consecutive period-mean Tw pairs for the same model, station,
cycle. Raw and vertical variants evaluated on identical windows;
overlapping windows are dependent and not operational machine tests.
No invented ensemble probability or observed production.
