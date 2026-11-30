# SEPI-GEO-01b: cubetas térmicas a escala nativa (borrador v0.1, **sin congelar**)

**Estado (1-12-2026):** descriptores implementados y probados con DEM sintéticos (`scripts/geo01b_cubetas.py`).
Todavía **no** se han calculado sobre el DEM real: se hará con `SEPI_DATA`, fuera del repositorio. **No**
sustituye al CPI del motor: esa decisión depende de GEO-03.

## 1. Problema (de GEO-01, OBSERVADO)
El CPI es inestable a 30–90 m porque depende de que el punto caiga junto al cauce D8:
- Llívia: 4,8 → 0,0;
- Puigcerdà: 2,9 → ≈ 0;
- Das: 2,9 → 3,99.

Como el motor escala ΔTmax por CPI/CPI(Das), esa inestabilidad pasaría directamente al diagnóstico de inversión.

## 2. Descriptores candidatos (no dependen del cauce)

| Id | Descriptor | Definición | Hipótesis física |
|---|---|---|---|
| D1 | Profundidad hasta el collado de salida | Cota llenada por *priority-flood* (Barnes et al., 2014) − cota | Volumen de aire frío que la cubeta retiene antes de rebosar |
| D2 | Altura sobre el fondo (2 y 5 km) | z − mínimo del DEM en el radio | El aire frío se acumula en lo más bajo del entorno |
| D3 | Factor de vista del cielo (2 km) | 1 − media de sen²(ángulo de horizonte) en 8 direcciones (Zakšek et al., 2011) | Un horizonte cerrado reduce el enfriamiento radiativo, pero también protege del viento |

Combinaciones a evaluar en GEO-03 (sin elegir aquí): D1 sola, D2 a 5 km sola, D1 + D3 e índice CPI actual (V0) como
referencia.

## 3. Criterios de estabilidad (antes de mirar temperaturas)
Un descriptor es candidato solo si, entre GLO-90 y GLO-30 y entre un muestreo de 30 m y de 90 m:
- ρ de Spearman ≥ 0,9 en los 129 puntos del motor;
- y ningún pueblo de referencia (Das, Puigcerdà, Llívia, Bellver, Martinet) cambia de cuartil.

Los dos criterios son **propuestas** y se congelan antes de ejecutar GEO-03.

## 4. Fuera de alcance
- No cambia `src/pirineo_orografia.json` ni el motor.
- No usa observaciones: eso es GEO-03.
