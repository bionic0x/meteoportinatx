# ALP · sensitivity to vertical interpolation gap / sensibilidad al salto vertical

Experimental offline replay of a previously frozen single-run probe. No additional NWP API request. Verify each raw response SHA-256 and reproduce the original 1500 m coverage denominator before comparing 1750 and 2000 m. Reject unconfirmed cycles and never extrapolate.

`PYTHONPATH=scripts python scripts/alp_gap_sensitivity.py --root alp-probe-evidence --out gap-sensitivity.json`

ES: el objetivo es medir cuánto cambia la cobertura potencial y el número de muestras Tw ≤ −2/−4 °C. No son horas continuas ni producción real. El límite operativo permanece en 1500 m. Para elegir otro límite se requieren observaciones QC independientes y evaluación de error T/Td/Tw en pares comunes y cobertura adicional, por cota, horizonte y régimen; no seleccionar por cobertura sola. El run 50320744879 es una evidencia candidata, no un origen fijo requerido por el código.

EN: this is coverage sensitivity, not a skill benchmark. Synthetic cases establish only algorithm behaviour; frozen real replay and observation-based verification remain separate gates.
