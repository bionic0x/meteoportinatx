# H10.3 — Resource constraints / Restricciones de recursos

Standalone scenario-only hourly dispatch. Required: reservoir capacity, initial volume, protected reserve, refill and withdrawal limit; circuit flow, total dynamic head (including nozzle pressure), pump efficiency and power cap; site power; weather-limited machine flow, minimum stable flow, fixed power and retention. Unknown inputs fail closed. No inferred capacities.

Pump energy = rho*g*head/(3.6e6*efficiency) kWh/m³. Refill before withdrawal is a conservative overflow convention; no within-step timing. Greedy deterministic priority, not an optimizer. Independent circuits, shared reservoir and site power. No pipe network pressure solution, shared upstream pumping or ramp constraints. Outputs water, snow retained, losses, electrical energy and storage residual.

El inventario existente GEO-05 registra caudales agregados declarados para Grandvalira, Ordino y Pal Arinsal, pero no acredita topología hidráulica, volumen útil ni potencia simultánea. No se asignan estos valores automáticamente ni se extrapolan a Masella. Los parámetros de este núcleo son escenarios, no explotación observada. No modifica H9 ni RC3/RC4. Pendiente integración meteorológica, control por espesor, optimización, curvas de fabricante y datos operativos.

Run: `python -m unittest discover -s tests -p test_alp_resource_constraints.py`.
