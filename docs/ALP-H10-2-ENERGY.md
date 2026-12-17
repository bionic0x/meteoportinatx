# H10.2 — Surface energy ledger / Balance energético superficial

Experimental standalone kernel. All fluxes in W/m², positive into snow, step at most 3600 s. State: solid and liquid kg/m², cold deficit J/m². Explicit shortwave, longwave, sensible, latent, ground and rain heat. Incoming longwave is multiplied by emissivity; outgoing uses Stefan–Boltzmann. Latent ice-vapor mass and energy must agree. Melt only after cold deficit is satisfied; cooling refreezes liquid first. Runoff and unused energy are reported; numerical closure is not validation of physical skill.

Núcleo independiente experimental. No sustituye H9 ni modifica RC3. No estima todavía flujos turbulentos, temperatura superficial, radiación topográfica, precipitación entrante, densificación ni conducción interna. La retención líquida del 5% es un supuesto provisional. El calor de lluvia es externo; su masa debe contabilizarse fuera de este módulo. Sin nieve, se requiere otro modelo de superficie. No hay datos reales ni calibración. La sublimación/deposición se prescribe conjuntamente con el flujo latente, no se predice. El déficit térmico es un depósito agregado, no un perfil de temperatura.

Tests: `python -m unittest discover -s tests -p test_alp_surface_energy.py`.

## Experimental validity domain / Dominio de validez

The bulk cold reservoir uses constant ice heat capacity (2100 J kg⁻¹ K⁻¹).
Reject initial or resulting states whose equivalent bulk cold deficit exceeds
80 K per remaining ice mass; this is a conservative model-domain cutoff,
not a universal snow-temperature bound. No clipping, no artificial energy
sink. Nonzero vapor exchange with pre-existing cold content is unsupported:
the sensible enthalpy carried by exchanged ice is not specified. Explicitly
reject rather than silently conserving the old cold reservoir with changed
mass. Vapor exchange starting at zero cold content remains a prescribed
bulk approximation, not a prognostic sublimation/deposition solver.

ES: el límite de 80 K es provisional y no calibrado. Si el paso sale de este
dominio, no devuelve un estado ni una energía corregida artificialmente.
La interacción masa-entalpía en nieve fría requiere una formulación explícita
antes de acoplar H9/H10. No cambia el motor operativo.

Partial refreezing consumes all available cooling at the phase boundary;
only cooling beyond complete refreezing adds cold content. This explicit
branch avoids a floating-point cold deficit coexisting with liquid water
and invalidating the next timestep. No physical energy cutoff is clipped.

ES: la recongelación parcial consume todo el enfriamiento sin generar déficit
térmico. Solo se acumula frío tras recongelar toda el agua; así el redondeo
no produce un estado que el siguiente paso rechace.
