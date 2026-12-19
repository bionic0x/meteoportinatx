# Grandvalira — synthetic positive-melt and rain-on-snow benchmark

Depends on #373; must not merge before the parent is integrated and its CI passes. Four explicitly synthetic profiles, 25 kg/m² initial SWE, retention caps 0.02/0.05/0.10, two integration steps 300/120s, 24 trajectories. No provider requests or claims about a real warm episode. No vapor in these stress profiles; it isolates enthalpy, phase transitions and immediate drainage. Flux Q is prescribed nonlatent energy, not a meteorological prediction.

| Profile | Initial condition | First segment (3h) | Second segment (3h) |
|---|---|---|---|
| warm_then_cool | dry -5 C | +100 W/m² | -80 W/m² |
| rain_on_cold | dry -5 C | zero Q, 1 mm/h rain at 4 C | -40 W/m² |
| warm_wet_rain | 0 C, 2% liquid | +80 W/m², 0.5 mm/h rain at 5 C | -60 W/m² |
| isothermal_melt | dry 0 C | +100 W/m² | none |

Closed-form oracle for isothermal melt: M=100*10800/Lf; D=max(0,(M-f*25)/(1-f)). Independent local execution of same bucket advance/state equations: max mass residual 1.7142e-13 kg/m², max energy residual 2.3283e-9 J/m², max analytic drainage discrepancy 2.4425e-15 kg/m². Temperature/drain step differences are near roundoff because these are piecewise constant, no-vapor profiles, not evidence of convergence of dynamic atmospheric forcing.

For warm_then_cool, melt 2.447605 mm for each cap; drainage 1.987352 / 1.260637 / 0 mm and refreeze 0.460253 / 1.186968 / 2.447605 mm. Final T -14.6974 / -9.3787 / -0.8857 C. For rain_on_cold, 3 mm rain at 4 C, runoff proxy 1.841293 / 1.015228 / 0 mm. For warm_wet_rain, drainage 4.235534 / 3.532446 / 2.256470 mm. These illustrate why initial liquid and retention capacity matter; no calibration or observed runoff. Homogeneous layer, equilibrium phase, immediate drainage, no internal conduction or delayed percolation. Full melt remains outside scope of kernel.

ES — ensayo físico sintético, no validación meteorológica. Cuatro nuevos tests de conservación, solución analítica, lluvia y rehielo; se reejecutan los seis contratos de #373. Pendiente CI. Siguiente puerta científica: seleccionar episodio cálido real con forzamientos archivados, observaciones de SWE/temperatura/lluvia y drenaje si existen; no afirmar habilidad hasta compararlos. No operación H10 ni apertura de pistas.
