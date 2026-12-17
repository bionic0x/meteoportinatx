# H10.1 — Observational initialization / Inicialización observacional

Experimental adapter; no RC3/RC4 publication changes. / Adaptador experimental; sin cambios de publicación RC3/RC4.

Physical volume gate / Control de volumen: solid_density_kg_m3 is dry bulk density (solid mass per measured layer volume). Ice volume (solid mass / 917 kg/m³) plus liquid volume (liquid mass / 1000 kg/m³) must fit the measured depth. Impossible mixtures return UNKNOWN; direct H9 state replay rejects them too. La comprobación no convierte un punto de muestreo en una medida de toda la pista.

Input JSON schema: alp-snow-observations/1, records array. Each record requires piste_id, observation_id, source, kind=instrumental, qc=PASS, representativeness=direct_piste_sample, observed_at and available_at (UTC), depth_cm, solid_density_kg_m3, liquid_mm and corresponding depth_uncertainty_cm, density_uncertainty_kg_m3, liquid_uncertainty_mm. Availability must precede the forecast cutoff. Default maximum age is 24 h, experimental, not calibrated.

Output state follows H9 (solid kg/m², liquid kg/m², solid volume m³/m²). Bounds are deterministic input envelopes, not confidence intervals. No density imputation, station-to-piste transfer, operator-report assimilation, or whole-piste claim. Ambiguous latest samples fail closed. No live observations supplied. Integration into H9 replay and real-source adapters remain pending.

La salida conserva las unidades H9 y procedencia. Los intervalos son envolventes de entrada, no probabilidades. Sin densidad medida, sin estado; sin transferencia automática desde estaciones ni partes comerciales. El límite de 24 h es provisional. Falta integrar fuentes reales, verificar representatividad y conectar el estado al replay H9.

Run / ejecutar:
`python scripts/alp_snowpack_observations.py --observations input.json --piste-id ID --as-of 2026-12-17T02:00:00Z --out init.json`
`python -m unittest discover -s tests -p test_alp_snowpack_observations.py`

## Explicit-state replay / Replay con estado explícito

The library function replay_sample connects the adapter to H9 natural-only physics without publication. It requires the observation exactly at the start of the first hourly interval, and availability before the first valid hour. No implicit ageing/spin-up. This is a sample-level replay; real-source adapters, uncertainty propagation through time and full pipeline integration remain pending.

La función replay_sample conecta el estado medido con H9 sin publicación. Exige coincidencia temporal con el comienzo del intervalo y disponibilidad previa a su final. No extrapola el estado al conjunto de la pista.
