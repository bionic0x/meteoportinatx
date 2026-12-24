# XEMA 2023–2025 por meses

La consulta anual de `nivo_observed_sources.py` agota a menudo el tiempo de espera (4 de 6 el 24-12-2026). `scripts/nivo_xema_monthly.py` pide lo mismo mes a mes (dos estaciones, tres años, 72 consultas), con los mismos filtros, controles y denominadores.

- Hay una pausa entre peticiones. Un mes que falla se reintenta una sola vez, al final; tras tres fallos seguidos o 35 minutos se deja de preguntar.
- Meteocat omite el campo de validación en algunas lecturas. Se cuentan y se rechazan: nunca se dan por válidas.
- Un año solo se resume con sus doce meses respondidos; si falta alguno queda en `UNKNOWN` y se indica cuál. Un mes respondido sin datos baja la cobertura y se declara.
- La primera ejecución obtuvo 71 de 72 meses, pero no resumió ningún año porque no contemplaba las lecturas sin validación.
- Tres años no son una normal climática. La presión es estimada, no hay viento y no se afirma nada sobre producción de nieve.

Fuente: Meteocat, Dades Obertes de Catalunya.
