# ALP-02b — Lifts / Remontes

33 operator-declared records (17 Masella, 16 La Molina), static inventory,
consulted 2026-12-17. Sources: https://www.masella.com/es/paginas/remontes and https://pirineu365.cat/wp-content/uploads/2026/11/planol_hivern_molina_digital_2027.pdf.
The La Molina PDF table was accessible in extracted text; screenshot retrieval
failed. The gondola is one aggregate record; its two operational sections
must not be treated as two independent full-length lifts. Pista Llarga
appears twice (chair and carpet): stable IDs distinguish them.
Masella publishes seats and journey duration, La Molina vertical and nominal
hourly capacity; missing values are null, not inferred. No actual wait times.

The report and official La Molina 2026-27 plan differ on several capacities,
notably Cap de Comella (2700 p/h in plan), Torrent Negre (2200), El Llac (1470)
and Roc Blanc (2200). Preserve the operator plan values as declared.

## Capture and replay
    python3 scripts/alp_lifts.py --capture --raw /tmp/alp-aerialways.json --out /tmp/alp-crosswalk.json
    python3 scripts/alp_lifts.py --raw /tmp/alp-aerialways.json --out /tmp/alp-crosswalk.json

Direct Overpass access failed due to DNS in the execution environment.
No real capture or crosswalk counts are claimed. Archive replay requires
a captured response envelope, containing original OSM nodes, geometry and
tags. Exact normalized name and compatible type only generate candidates.
No nearest-neighbor assignment, no proof of ownership, no automatic edges.
A unique candidate still requires review. Access nodes, gondola section
geometry and travel directions remain pending.

ES: El parte oficial de Masella distingue apertura solo para transporte
(por ejemplo Masella Jet en la apertura de diciembre) de acceso a pistas.
Esto requiere un modo operativo separado en the future ingestion contract;
this PR does not change the existing operational engine.
Source: https://www.masella.com/es/infoneu .
