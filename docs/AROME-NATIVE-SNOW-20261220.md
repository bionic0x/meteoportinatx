# AROME · native snowfall availability (2026-12-20)

Source: Météo-France, Licence Ouverte 2.0.
- Official specification 06/08/2025, pp. 2, 6, 8: https://donneespubliques.meteofrance.fr/client/document/doc_arome_pour-portail_20250806_410.pdf
- Official 0.01° data catalog: https://www.data.gouv.fr/datasets/donnees-arome-resolution-0-01deg
- Provider availability monitor: https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/1991311361/

Native NEIGE is accumulated snow precipitation mass in kg/m²; distinguish EAU, GRAUPEL, existing snow water mass and depth. Native 0.01° hourly grid documented to 51h. The existing Open-Meteo adapter readback shows 0/3312 snow samples, not proof native NEIGE is absent. Do not equate 1 kg/m² with 1 cm of fresh snow. AROME 44/72h precipitation support remains partial.

Bounded pilot: 20 Dec 06Z, +1h, exact public OVH object path pattern grounded in catalog; SP2 and SP1 candidate package paths, at most two requests, each 64 MiB ceiling. No secret, quota expansion of operational collector or provider alias. Retain bytes + SHA and inspect metadata; only an exact tsnowp, lfpw, accumulation 0–1h, surface, kg/m² and 0.01° grid qualifies. Missing files, different local codes or units stay UNKNOWN and are reviewed from inventory; no claim of provider absence. Source cycle 06Z is retrospective by acquisition time. This test does not provide operational snowfall, density/SLR, skill, or an entire 51h trajectory. Next step: independently pin actual GRIB metadata and common interval before deaccumulation of successive samples.
