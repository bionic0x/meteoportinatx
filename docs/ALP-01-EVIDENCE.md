# ALP-01 — Operator evidence / Evidencia del operador

Consulted 2026-12-17. See `datos/alp/inventario-20261217.csv`.
Class A means a claim published by the operator, not independent measurement.
The register is static evidence, never a current operational report.

- Masella: 74 km, 53 km snowmaking, 587 guns, 65 pistes, 17 lifts.
- La Molina: 71 km, 43 km snowmaking, 16 lifts. Spanish operator page states
  66 pistes; Catalan page (https://pirineu365.cat/lamolina/estacio/planol-de-pistes/)
  states 67. Preserve the discrepancy; no unified piste count yet.
- Alp 2500: 145 commercial km. The independent 116 km figure remains pending
  until the original measurement and its method are obtained.
- Operator tariffs: adult online 57 EUR/day or 328.50 EUR/6-day loyalty pack;
  separately priced insurance and card. Do not infer pack conditions or
  other prices from the report.

ES: El inventario confirma declaraciones del operador, no la longitud
geometrica ni el estado de apertura. Los caudales, potencia, numero actual
de canones de La Molina y la capacidad simultanea siguen desconocidos.
La fuente francesa de Masella conserva una referencia 23-24, por lo que la
fecha de consulta no demuestra una renovacion del inventario de maquinas.
EN: Consultation date does not establish inventory vintage or actual installed
capacity. Do not feed these records into live opening or hydraulic controls.

## ALP-02 inputs / Entradas
Official maps: https://www.masella.com/es/paginas/mapa-pistas and
https://pirineu365.cat/es/lamolina/estacion/mapa-de-pistas/.
Crosswalk the existing GEO-05 OSM piste segments against named official pistes;
retain unknown direction and connectivity until reviewed. Do not assign
official lengths to OSM fragments or declare links open from static maps.
