# H10.2 — Surface energy ledger / Balance energético superficial

Experimental standalone kernel. All fluxes in W/m², positive into snow, step at most 3600 s. State: solid and liquid kg/m², cold deficit J/m². Explicit shortwave, longwave, sensible, latent, ground and rain heat. Incoming longwave is multiplied by emissivity; outgoing uses Stefan–Boltzmann. Latent ice-vapor mass and energy must agree. Melt only after cold deficit is satisfied; cooling refreezes liquid first. Runoff and unused energy are reported; numerical closure is not validation of physical skill.

Núcleo independiente experimental. No sustituye H9 ni modifica RC3. No estima todavía flujos turbulentos, temperatura superficial, radiación topográfica, precipitación entrante, densificación ni conducción interna. La retención líquida del 5% es un supuesto provisional. El calor de lluvia es externo; su masa debe contabilizarse fuera de este módulo. Sin nieve, se requiere otro modelo de superficie. No hay datos reales ni calibración. La sublimación/deposición se prescribe conjuntamente con el flujo latente, no se predice. El déficit térmico es un depósito agregado, no un perfil de temperatura.

Tests: `python -m unittest discover -s tests -p test_alp_surface_energy.py`.
