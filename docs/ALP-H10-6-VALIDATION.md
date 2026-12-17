# H10.6 — Prospective validation / Validación prospectiva

Paired continuous scoring for depth (cm) and SWE (mm) at exact 24/48/72-hour leads. Match domain, sample, event, target, valid timestamp and forecast issue; both H9/H10 required. Forecast receipt before validity, observation availability after measurement, explicit instrumental QC, uncertainty and evidence/config digests. Report MAE, RMSE, signed bias, paired MAE difference and empirical interval coverage by target/lead. No pooling units or claims of calibrated coverage. Archive exact evidence via existing private content-addressed store; local clock and declared labels are not independently authenticated. Score accepts records and does not verify receipt objects itself.

Pruebas sintéticas exclusivamente. No hay observaciones nuevas, resultados de habilidad ni acoplamiento automático a los módulos H9/H10. Falta integrar productor de previsiones congeladas, verificar recibos contra almacenamiento persistente, validar identidad espacial y fuente, recuperar observaciones reales y calcular incertidumbre por bloques de eventos independientes. No se convierte una mejora descriptiva en evidencia causal o predictiva. No modifica RC3/RC4.

Run: `python -m unittest discover -s tests -p test_alp_snowpack_validation.py`.
