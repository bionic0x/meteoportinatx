# AROME · vertical-reference audit (2026-12-21)

Status: RESEARCH / M2-S blocked. Preserve #714 failure, #715 discrepancy and #716 original receipt. No scientific promotion.

## Provider evidence

- Météo-France, [ARPEGE/AROME parameter glossary, 22 July 2015](https://donneespubliques.meteofrance.fr/client/document/description_parametres_modeles-arpege-arome-v2_184.pdf), pp. 1, 5, 6, 9–10. ALTITUDE represents the exported domain relief above sea level, distinct from internal model orography. Height-level diagnostics use that exported reference; P(sol) is the prognostic pressure of the internal model surface. Treat geometric height, geopotential height and relative height as distinct.
- Météo-France, [22 October 2015 AROME package update](https://donneespubliques.meteofrance.fr/client/document/packages_arome-maj_octobre2015_193.pdf): identifies ALTITUDE in SP2. Historical documentation supports the semantic hypothesis but does not establish the 2026 EURW1S40 configuration or datum by itself.
- [Official 0.025-degree catalogue](https://www.data.gouv.fr/datasets/donnees-arome-resolution-0-025deg) and [current model documentation](https://confluence-meteofrance.atlassian.net/wiki/spaces/OpenDataMeteoFrance/pages/621019138/): EURW1S40 output grid, GRIB2, hourly labels. Native dynamical model resolution is distinct from the dissemination grid.
- [Météo-France release announcement, 19 March 2026](https://meteofrance.com/presse/des-modeles-meteorologiques-plus-performants): upgraded forecast chain, not proof of orography change.

## Exact contemporary receipt

Run 50777600301 / job 156695665370, original head d0b73f6810279f9b754762430e16747a619c9606; artifact 17426817837 (41,012,837 B, SHA256 a554b8ccd428e3259f937f6e2e567bd58197e088c72bd187d3ccbbccce3a51dd). Independent local rehash and CRC, Drive copy digest verified. SP2 20 Dec 12Z 50,165,323 B, SHA256 61fc3c268da7f02c453b09e08694483a5ba4ab5a4ff8b5783c20e6e95a7215d0, provider Last-Modified 20 Dec 15:34:27 GMT. GRIB centre lfpw, generatingProcessIdentifier 204, tablesVersion 15, localTablesVersion 0, parameter 0/3/6, surface, m, grid hash 197b78e9c25041d4fd2df732118058b6. The process identifier is not a verified mapping to the operational cycle designation. No explicit surface geopotential/altitude parameter beyond 0/3/6 in this package.

100/100 exact equality of sampled SP2 heights against original 06Z. This is cross-cycle repeatability of a published field, not independent evidence of the internal terrain. Compare #714: 0/100 against dated 2025 constant, maximum absolute difference 186.765m; #715 MAE 74.03m, no simple +/-1 cell shift improvement.

## Revised physical contract

Do not use the 2025 constant to replace 2026 SP2; do not identify SP2 with internal orography. Keep M2-S blocked; preserve the 1m tolerance and 500m gap. An independent contemporaneous datum witness is needed (provider-confirmed output reference, or height-coordinate geopotential and height fields at identical grid/cycle with explicitly established reference). Do not use P(sol) as pressure at the exported ALTITUDE + 2m. Require a consistent geometric/geopotential vertical conversion and pressure support before mixing pressure and height coordinates.

Prefer a separately named experimental height-coordinate M2-H: T(2m) and temperature at explicitly documented above-output-reference levels, same grid/cycle/cell, no below-ground extrapolation, fixed selection independent of temperature and observations, bounded gaps. Confirm 2026 semantics before numerical use. Keep pressure-only M2, M2-S and M2-H distinct, compare M0/M1/M2/M2-S/M2-H only on mature common observed support. No provider-specific corrections, operational weights or implied skill.

CI repair in this revision removes an unused import flagged by Ruff; does not change executed acquisition or comparisons. Prior real receipt belongs to the original head, not this new one.
