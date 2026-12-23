# A1 — Shadow temperature replay v0.1 / Reproducción experimental

ES: primera prueba de corrección aditiva de sesgo térmico de provider_downscaled.
Solo dos snapshots A1 experimentales restaurados y verificados externamente;
la publicación real UTC del paquete de entrenamiento se aporta al programa.
El módulo no atestigua esa fecha. No usa observaciones adquiridas después de
la congelación y excluye runs solicitados antes o en el corte. Reutiliza el
control de QC y maduración de 48h. Deduplica por ventana instrumental dentro
de estación/modelo/horizonte, seleccionando primera publicación, sin escoger
por error. No mezcla altitudes ni estaciones; exige ubicación estable exacta
(conservador). Corrección menos bias limitada a ±2 °C; umbral provisional
30 ventanas únicas y 10 días UTC por estrato, no prueba de independencia.
MAE, RMSE y sesgo sobre las mismas filas. Sin ajuste de lluvia, probabilidades,
BSS ni clasificación sinóptica (UNKNOWN). No se suma entre snapshots.
Sin parejas o historia suficiente, no se emite corrección. No modifica
previsiones, alertas, ledger oficial ni pesos. No acredita capacidad predictiva.

EN: read-only retrospective chronological replay, not an actual prospective
shadow issuance. Verified archived training publication is an external input,
not an attestation; fixed rules must be frozen before prospective use.
The thresholds are experimental, not statistically certified. A next step is
independent episode blocks, multiple nonoverlapping holdouts, real frozen
shadow predictions before validity, and a separate authorization gate.

    python scripts/a1_shadow_replay.py --training /private/train/matches.json --evaluation /private/eval/matches.json --training-published-at UTC_TIMESTAMP

Si `matches.json` está fragmentado (`matches-part-NNN.json`), debe leerse dentro
del paquete restaurado completo, con su carpeta `indice/`. / A sharded
`matches.json` must stay inside its complete restored package, with `indice/`.

Use only original restored verified packages, not reconstructed historical
predictions. No automatic scheduling or deployment integration.
