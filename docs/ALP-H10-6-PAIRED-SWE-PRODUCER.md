# H10.6 P0.1 — Paired SWE candidates / Candidatos SWE pareados

Refs #480. Offline, research only. One exact normalized forcing bundle and one
initial observation bundle are consumed by H9 and H10. The producer calls the
existing H9 mass/volume step, H10 deposition and wet enthalpy/retention steps,
and neutral turbulent exchange. No new provider acquisition or cron.

## Input and support

- `alp-paired-swe-forcing/1`, basis `conditional`: domain, piste_id, event_id,
  provider/model, explicit support (sample_id, footprint_id, lat, lon,
  elevation_m), cycle_at, issued_at, acquired_at, exactly 72 hourly interval
  ending timestamps from issue+1h through +72h.
- Fields per hour: air_c, tw_c, dewpoint_c, pressure_hpa, wind_ms, sw_w_m2,
  lw_w_m2, snow_mm, rain_mm. All required; no missing-to-zero, native phase
  must be resolved by upstream provenance, not inferred from non-snow mass.
  Hourly radiation/atmospheric means held constant; masses are hourly totals.
  This is a declared normalized contract, not a native decoder.
- Initial state: existing `alp-snow-observations/1`, directly sampled,
  matching support exactly, measurement at issue boundary and available by
  issue, with depth, solid density, liquid and uncertainties per H10.1.
  Require dry nonbare pack plus declared instrumental bulk temperature.
  The strict boundary excludes delayed measurements; no spin-up or interpolation.

## Physical comparison

Natural inputs only, common prescribed phase masses and shortwave forcing,
common albedo .8; H9 transmission 1 and native solid mass override. H10 uses
120 s substeps, neutral exchange .002, zero basal heat, rain at 0 C and
air-capped solid temperature. H9 retains its empirical melt/refreeze/volume
scheme and rain heat treatment. H9 retention .05 of ice and H10 .05 of total
mass are different definitions. These are explicit model-policy differences,
not an isolated causal comparison of one physical mechanism. No observed
grooming, production, or unresolved phase included. Return SWE only at
24/48/72 h with independent mass closure for both and H10 energy closure.
If any hour or state is unsupported, the batch fails without partial scoring.

## Freeze / congelación

`build(forcing_raw, observations_raw)` is a deterministic conditional replay.
`freeze(root, forcing_raw, observations_raw)` checks the local clock before
the first interval ends, then archives the two exact inputs, result evidence,
configuration snapshot (including selected source file hashes) and six
standard H10.6 forecast receipts under one final content-addressed manifest.
A manifest is the completion marker, not a filesystem transaction; orphan
objects are possible if a write fails. The paired manifest must be restored
and authenticated by a future consumer before scoring; do not score loose
receipts. No independent time witness, remote readback, runtime attestation,
source authenticity, spatial representativeness, uncertainty propagation or
scientific skill claim. No actual forecast data supplied in this PR.

ES: candidato experimental SWE únicamente. No se calcula espesor H10 ni
producción real. Las diferencias de parametrización se mantienen explícitas.
El estado inicial es el mismo en ambos motores; no se mezcla una previsión
con otro ciclo meteorológico. Los campos horarios, identidad y cronología
declarados necesitan verificación de fuentes y soporte físico aguas arriba.
El archivo local no equivale a evidencia prospectiva independiente.
`operational_release_ready=false`. Pendiente conectar el adaptador a una
captura canónica autorizada, verificar recibos y validar con observaciones.

Tests: `python -m unittest discover -s tests -p test_alp_h10_paired_swe_producer.py -v`.
