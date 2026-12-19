# H10.6 — Prospective validation / Validación prospectiva

Paired continuous scoring for depth (cm) and SWE (mm) at exact 24/48/72-hour leads. Match domain, sample, event, target, valid timestamp and forecast issue; both H9/H10 required. Forecast receipt before validity, observation availability after measurement, explicit instrumental QC, uncertainty and evidence/config digests. Report MAE, RMSE, signed bias, paired MAE difference and empirical interval coverage by target/lead. No pooling units or claims of calibrated coverage. Archive exact evidence via existing private content-addressed store; local clock and declared labels are not independently authenticated. Score accepts records and does not verify receipt objects itself.

Pruebas sintéticas exclusivamente. No hay observaciones nuevas, resultados de habilidad ni acoplamiento automático a los módulos H9/H10. Falta integrar productor de previsiones congeladas, verificar recibos contra almacenamiento persistente, validar identidad espacial y fuente, recuperar observaciones reales y calcular incertidumbre por bloques de eventos independientes. No se convierte una mejora descriptiva en evidencia causal o predictiva. No modifica RC3/RC4.

Run: `python -m unittest discover -s tests -p test_alp_snowpack_validation.py`.


## P0.2 — Local receipt restoration / Restauración local de recibos

The existing receipt schema is unchanged. Forecast registration optionally accepts
the exact configuration bytes via `register(root, "forecast", record, evidence, configuration=...)`.
The existing SHA-256 object store remains the sole archive format; no network or new
acquisition is introduced.

`restore_receipt(root, digest)` independently reads the receipt, evidence and
forecast configuration from the content-addressed store. It checks all hashes,
the canonical envelope, record semantics, and the declared chronology. Missing
configuration objects, malformed records, corrupt objects, and late forecasts
fail closed. `audit_receipts(root, digests)` also rejects repeated digests and
duplicate forecast or observation identities. Legacy records without archived
configuration cannot pass this strict audit until the exact bytes are available;
no substitute or reconstructed configuration is accepted.

ES: el resultado es un inventario de integridad local, no una acreditación
prospectiva. Los hashes no demuestran por sí mismos cuándo existía el objeto ni
que la configuración o evidencia generaran la predicción declarada. Tampoco
demuestran identidad espacial, representatividad, QC instrumental independiente
o persistencia remota. El auditor no llama al scorer ni habilita la promoción.
Los flags de readback remoto, cronología independiente, soporte espacial,
scoring prospectivo, habilidad y release operativa permanecen en false.
No se modifica el scorer descriptivo previo ni sus resultados históricos.

Pending / pendiente (#480): productor canónico H9/H10 con configuración y
estado inicial congelados, adaptador de restauración remota y marca temporal
independiente, soporte espacial explícito, ingestión instrumental QC y análisis
por episodios. Synthetic tests only; no scientific skill claim.
