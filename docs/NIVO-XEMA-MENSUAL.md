# XEMA 2023–2025 por meses

La consulta anual de `nivo_observed_sources.py` agota el tiempo de espera. `scripts/nivo_xema_monthly.py` pide lo mismo mes a mes (dos estaciones, tres años, 72 consultas), con los mismos filtros, controles y denominadores.

- Cada mes se pide una sola vez, con pausa. Tras tres fallos seguidos se deja de preguntar.
- Un año solo se resume con sus doce meses; si falta alguno queda en `UNKNOWN` y se indica cuál.
- Tres años no son una normal climática. La presión es estimada, no hay viento y no se afirma nada sobre producción de nieve.

Fuente: Meteocat, Dades Obertes de Catalunya.
