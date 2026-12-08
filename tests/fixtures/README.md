# Fixtures reales de la rejilla de rutas del Pirineo (issue #32)

Datos sin información personal. No contienen claves: Open-Meteo no usa clave en el plan gratuito.

| Archivo | Qué es | Procedencia |
|---|---|---|
| `pirineo_grid_real_20261208.json` | `grid.json` publicado por el sitio: salida real de `pirineo.src_grid_om()` con datos reales de Open-Meteo (`meteofrance_arome_france_hd`, 128 celdas, 7 variables, 16 bloques de 3 h, 48 h, tiempos UTC). Copia íntegra, sin editar. | `https://bionic0x.github.io/meteoportinatx/pirineo/api/grid.json`, descargado el 2026-12-08 hacia las 21:00 UTC (`Last-Modified: 2026-12-08 18:52:34 GMT`; primera hora `2026-12-08T18:00`). Consulta que lo generó: `https://api.open-meteo.com/v1/forecast?hourly=temperature_2m,dew_point_2m,precipitation,snowfall,wind_speed_10m,wind_gusts_10m,freezing_level_height&models=meteofrance_arome_france_hd&forecast_hours=48&timezone=UTC&latitude=…&longitude=…` (128 pares lat/lon, ver `src/pirineo.py`). |
| `open_meteo_429_20261208.json` | Respuesta real **HTTP 429** de Open-Meteo (cuota diaria agotada para la IP de salida) con sus cabeceras de cuota. | Una sola petición de prueba, el 2026-12-08 21:02:50 UTC, a `https://api.open-meteo.com/v1/forecast?hourly=temperature_2m,dew_point_2m,precipitation,snowfall,wind_speed_10m,wind_gusts_10m,freezing_level_height&models=meteofrance_arome_france_hd&forecast_hours=12&timezone=UTC&latitude=42.50,42.50,42.55,42.55&longitude=1.70,1.75,1.70,1.75`. No se reintentó. |

**Lo que no hay:** la respuesta cruda de Open-Meteo (lista de 128 objetos `hourly`) no se pudo guardar: la única petición devolvió 429. El fixture de rejilla es la salida ya procesada por el generador, no su entrada.

**Licencia y atribución:** datos meteorológicos de [Open-Meteo.com](https://open-meteo.com/), licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); modelo AROME de Météo-France. Proyecto experimental: no es un aviso oficial.

**Conservación:** son instantáneas para tests de contrato. Se sustituyen (no se acumulan) si cambia el formato de la rejilla; no sirven para verificar la calidad del pronóstico.
