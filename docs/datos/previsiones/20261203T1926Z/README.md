# Previsión experimental a 10 días · emisión 2026-12-03 19:26 UTC (congelada)

**Experimental, en sombra.** No es un aviso oficial ni sustituye a AEMET, Meteocat, SMA o Météo-France. Las probabilidades son frecuencias del ensemble, no probabilidades calibradas.

- **Motor:** `scripts/f3_prevision10d.py`.
- **Datos:** Open-Meteo.
  - Previsión principal: ECMWF IFS ENS 0,25°, 51 miembros, 240 h.
  - Contraste de precipitación: GEFS (31 miembros) e ICON-EU-EPS (40 miembros, ~5,5 días).
- **Integridad:**
  - SHA-256 de las respuestas: `56efa5159ae37579…`.
  - SHA-256 de `prevision.json`: `47d827bb…02cc8a`.

## Método

Por estación, cota (1.700/2.000/2.300/2.600 m) y miembro:
- **Motor experimental:** T y Td interpoladas en el perfil del miembro (2 m sobre la superficie del modelo, 850 y 700 hPa). Fuera del perfil, UNKNOWN.
- **Motor de referencia (gradiente fijo):** la T a 2 m llevada a la cota con −6,5 °C/km. Es el comportamiento del panel por cotas actual.

Ventana de innivación: al menos 4 h seguidas de Tw ≤ −2 °C entre las 17 y las 09 UTC.

Nieve en la cota: precipitación con Tw ≤ +0,5 °C y relación nieve/agua según Tw. Heurística, sin calibrar.

## Límites

- **Resolución 0,25°:** las estaciones comparten celda.
  - Masella = La Molina.
  - Font-Romeu = Les Angles = Formiguères.
  - Grandvalira = Porté-Puymorens.
- **Cubetas frías de fondo:** no las resuelve (Das, Pla de Masella).
- **Cotas UNKNOWN:** las que quedan por debajo de la superficie del modelo (p. ej. 1.700 m en Grandvalira, cuya celda está a 2.101 m).
- **Pendiente de evaluar:** esta emisión se contrastará con XEMA y con la producción observada cuando termine el periodo.
