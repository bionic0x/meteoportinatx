# ALP Intelligence / Ski operations (experimental v0.1)

ES: Extension de MeteoPortinatx, no un motor meteorologico paralelo.
EN: An extension of MeteoPortinatx, not a parallel weather engine.

## Scope / Alcance

GEO-05 E1-E5 already provides manufacturer evidence, OSM/DEM, microclimate,
hydraulic simulation and forensic packages. Reuse those modules; do not
replace their assumptions with report figures.

The new pure Python module computes:
- Directed connectivity from each access, with confirmed and possible
  reachability, distinct piste lengths and unknown/stale edge states.
- Daily observation coverage, km-days and days above 50% / 80% availability.
- Explicit user-supplied cost scenarios and integer break-even days.

ES: El inventario topologico completo, telemetria, historico diario, apertura
por pista y tarifas oficiales no se han obtenido en este PR. No se declaran
aperturas futuras. Una arista posible no garantiza retorno.
EN: No complete network, telemetry, daily historical series, piste opening
forecast or verified tariffs were acquired here. Possible edges do not
guarantee return.

## Run / Ejecutar

    python3 src/alp_intelligence.py connectivity graph.json
    python3 src/alp_intelligence.py availability season.json
    python3 src/alp_intelligence.py economics costs.json
    python3 -m unittest discover -s tests -p test_alp_intelligence.py -v

Connectivity input: JSON object with graph, as_of (ISO timestamp with timezone)
and optional max_age_hours (default 6, an experimental policy, not calibrated).
Graph contains nodes (unique strings), access (name -> node), pistes (piste
ID -> object with km or null), edges (unique id, from, to, kind in
piste/lift/transfer, optional piste_id, state, source). Each source is an
object with class A, HTTPS url and observed_at ISO timestamp. Source class
is an upstream assertion, not an independently authenticated operator feed.
Both directions must be represented explicitly when applicable.

Availability input: rows (date, km_open, source), start, end (inclusive
ISO dates), total_km (one consistent denominator, supplied explicitly).
Missing records stay unknown. Historical source timestamp refers to source
record time, not necessarily publication or daily measurement time.
Only class A records enter observed metrics.

Economics input: days, day_eur, pass_eur, optional transport_eur and
extras_eur (whole-trip totals). This is arithmetic, not live tariff advice.

## Evidence backlog / Evidencias pendientes

The user-supplied Alp 2500 audit dated 16 Dec 2026 is a research lead,
not a verified public source. Its figures must not populate operational JSON.
Masella official aggregate 587 cannons / 53 km is already documented by
INNIVACION-INVENTARIO.md and GEO-05; no new verification claimed.
La Molina cannon count, lift inventory, piste lengths, historical open dates,
prices, link closure statistics and water/energy constraints require
original sources. Preserve measurement method, season, date and source.
Do not infer production from cannon count.

## Next gates / Siguientes controles

1. Verify official resort inventories and crosswalk OSM piste segments.
2. Build reviewed topology with explicit links and directional restrictions.
3. Ingest dated operator state; track source freshness and coverage.
4. Collect daily records prospectively; compare with frozen NWP and GEO-05.
5. Develop a conditional opening forecast only after operator-labelled
   calibration. Keep it separate from operator declarations.
6. Integrate the console and public export once the input contract and
   data pipeline pass review. No deployment is implied by this module.

No avalanche bulletin, route safety or warning functionality is modified.
