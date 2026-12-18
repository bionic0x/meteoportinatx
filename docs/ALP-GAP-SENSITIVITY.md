# ALP · sensitivity to vertical interpolation gap / sensibilidad al salto vertical

Experimental offline replay of a previously frozen single-run probe. No additional NWP API request. Verify each raw response SHA-256 and reproduce the original 1500 m coverage denominator before comparing 1750 and 2000 m. Reject unconfirmed cycles and never extrapolate.

`PYTHONPATH=scripts python scripts/alp_gap_sensitivity.py --root alp-probe-evidence --out gap-sensitivity.json`

ES: el objetivo es medir cuánto cambia la cobertura potencial y el número de muestras Tw ≤ −2/−4 °C. No son horas continuas ni producción real. El límite operativo permanece en 1500 m. Para elegir otro límite se requieren observaciones QC independientes y evaluación de error T/Td/Tw en pares comunes y cobertura adicional, por cota, horizonte y régimen; no seleccionar por cobertura sola. El run 50320744879 es una evidencia candidata, no un origen fijo requerido por el código.

EN: this is coverage sensitivity, not a skill benchmark. Synthetic cases establish only algorithm behaviour; frozen real replay and observation-based verification remain separate gates.

## Real replay and permanent evidence

Run 50393314107 succeeded on 18 Dec 2026: original ZIP hash and CRC verified; each raw response hash and baseline reproduced. ECMWF 06 UTC: 2205/5040 known band-hours at 1500 m, 4725/5040 at both 1750 and 2000 m. Masella and La Molina each recover 1260/1260; Font-Romeu 1008/1260 and Arcalís 1197/1260 unchanged. ICON-EU unchanged. Both AROME sources excluded as UNKNOWN_SOURCE. No observed skill claim.

The first replay used an expiring Actions artifact, which the existing H04 regression correctly rejected. The separate manual main-only preservation workflow uses a supplemental immutable manifest and release (does not modify the original 18-seed release). Run **Archive ALP gap evidence (manual preservation)** before 25 Dec 2026, verify readback, then run **ALP frozen gap sensitivity (read-only)** manually. PRs run synthetic checks only. Missing archive fails the real replay, never silently falls back to temporary evidence. Permanent copy not yet verified.
