# H10.5 — Sector optimization / Optimización por sector

Exact bounded discrete search over explicit hourly actions, 1–72 hours. Lexicographic objective: worst-case connected terminal area, equal-weight mean area, electricity cost, water use. Directed prerequisite DAG must be provided as a scenario, not inferred from OSM candidate junctions. No scenario probabilities or operational opening claims. Shared reservoir, protected reserve, refill and hourly water/electricity caps. Losses are externally specified in kg; all scenarios share the same non-adaptive schedule. An interrupted search reports SEARCH_LIMIT, never optimality.

Búsqueda combinatoria experimental para instancias pequeñas; no escalable todavía a una estación completa. Las acciones individuales deben ser factibles; no se modelan restricciones conjuntas por circuito ni la red de remontes real. No integra automáticamente H10.1–H10.4. No sustituye RC3/RC4. Pendiente: MILP, restricciones compartidas por circuito, validación de conectividad, escenarios meteorológicos congelados, comparación con heurística y replay integrado.

Tests: `python -m unittest discover -s tests -p test_alp_sector_optimization.py`.
