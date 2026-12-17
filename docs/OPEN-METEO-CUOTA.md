# Open-Meteo: quién lo llama y qué pasa con un 429 (#256)

> Inventario del 17-12-2026 sobre `main` (9d72a8f). **OBSERVADO** = leído en los workflows o en el código; **UNKNOWN** = no medido. Proyecto experimental: un informe regional ausente no es un aviso ni significa calma.

## 1. Qué cambia en la publicación de Pages

- Antes, `scripts/build_zones.py` abortaba el despliegue entero si una zona regional no tenía previsión. Así pasó en el run 50138293425 (dd22738) con un HTTP 429 en Portinatx, aunque los observatorios principales ya estaban exportados.
- Ahora, si una zona no tiene previsión diaria completa en algún punto (HTTP 429, fallo de red o respuesta no válida):
  - se publica un **aviso de estado desconocido** con el motivo de cada punto y la hora de la edición;
  - no se publica ni el paquete `zone.zip` ni un informe anterior presentado como actual;
  - la otra zona y las descargas se publican con normalidad;
  - `zones/manifest.json` registra `status: UNKNOWN`, los puntos sin previsión y las entradas fallidas (motivo, nunca datos);
  - el paso deja una advertencia (`::warning`) y una tabla en el resumen del workflow con el número de entradas fallidas y de 429 por módulo.
- Un error de programación o de plantilla **sigue abortando** y deja intacto el sitio anterior.
- Los observatorios principales (`nowcast.py export` y `build_site.py --max-age-hours 4`) se publican antes de este paso y conservan su propia puerta de frescura, que no se toca.
- `fetch_json` (`src/zone_engine.py:112`) ya reintentaba 408, 429 y 5xx hasta tres veces, respetando `Retry-After` hasta 60 s. No se cambia.
- Pruebas de regresión en `tests/test_build_zones.py`:
  - un 429 simulado solo en Portinatx deja Portinatx en estado desconocido y Pirineo publicado;
  - un proveedor vacío deja ambas zonas en estado desconocido sin datos;
  - un fallo de plantilla sigue preservando el sitio.

## 2. Workflows programados que llaman a Open-Meteo (OBSERVADO)

| Workflow | Cadencia (UTC) | Qué llama |
|---|---|---|
| `deploy.yml` | `23 */6 * * *` y cada push a `main` que toque `src/`, `scripts/`, `tests/`, `lab/v07/asi.js`, `README.md` o el propio workflow (`deploy.yml:4-12`) | `nowcast.py export` (motores Portinatx y Pirineo) y `build_zones.py` (zonas regionales, 4 puntos × varios módulos) |
| `nwp-capture.yml` | `41 */2 * * *`; además se relanza sola tras unos 110 min (`nwp-capture.yml:12,121`) | `scripts/nwp_capture.py` |
| `a1-ensemble-archive.yml` | `37 */6 * * *` | `scripts/a1_ensemble_probe.py` |
| `nwp-station-archive.yml` | `17 */6 * * *` | `scripts/nwp_station_archive.py` |
| `ax-experimental.yml` | `17 3 * * *` | experimento Ax (geo05) |
| `nwp-proveedores.yml` | `47 9,21 * * *` | `scripts/provider_cycles.py`, que pide los metadatos de ciclo de los modelos (`pirineo_meta._meta_url`; que sea Open-Meteo es SUPUESTO) |

Solo a mano (`workflow_dispatch`): `a1-ensemble-probe`, `alp-rc4-stations`, `atmos-fields`, `geo05-ax-e2`, `nwp-station-probe` y `temporadas-aemet`. El hub (`src/nowcast_hub.html`) también consulta Open-Meteo desde el navegador de cada visitante, fuera del CI.

**Riesgo observado:** `deploy.yml` se ejecuta en casi cada push a `main`, porque casi todos tocan `src/`, `scripts/` o `tests/`. El 17-12 hubo decenas de fusiones, y cada una lanzó una adquisición completa que compartía la cuota de Open-Meteo con las capturas programadas. Que eso causara el 429 es **SUPUESTO**: Open-Meteo no informa de la cuota consumida.

## 3. Pendiente (criterio 3 de #256, que este cambio no cierra)

- El criterio pide «sin reintento en 429». `fetch_json` sí reintenta 429 (hasta tres veces, respetando `Retry-After` ≤ 60 s). Falta decidir si se mantiene, e inventariar la política de reintentos del resto de workflows.
- Si fallan **todas** las zonas, el despliegue sale en verde con una advertencia y la portada enlaza dos avisos de estado desconocido. Es visible, pero un 429 crónico podría pasar desapercibido. Decisión del titular: mantenerlo así o hacer fallar la job en ese caso.

- **UNKNOWN:** peticiones por hora reales. Hace falta medirlas en los logs de 7 días de estos workflows; no se ha hecho.
- Propuesta, a decidir: que un push a `main` no adquiera datos de nuevo si la última publicación tiene menos de N horas, o agrupar las fusiones (#258).
