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
- **Reintentos** (`src/zone_engine.py`, `retry_delay`/`fetch_json`), según la práctica habitual de clientes HTTP ante cuotas (RFC 6585 §4 y RFC 9110 §10.2.3 para `Retry-After`; espera exponencial con jitter):
  - solo se reintentan 408, 429 y 5xx, con tres intentos como máximo;
  - si el servidor manda `Retry-After` (segundos enteros o fecha HTTP), se espera lo que pide y nunca menos, con un mínimo de 1 s aunque pida 0 o una fecha pasada; un valor ilegible o negativo no se reintenta;
  - sin `Retry-After`, la espera es exponencial con jitter: 1–2 s antes del segundo intento y 2–4 s antes del tercero (la fórmula admite hasta 20 s, pero con tres intentos no se llega), para que varias capturas simultáneas no reintenten a la vez;
  - si la espera supera 60 s, se abandona esa fuente en esta edición en vez de bloquear el despliegue.
- **Corte por proveedor:** cuando una petición termina en 429 después de sus reintentos (o con una espera de más de 60 s), se da por agotada la cuota de ese host en esta ejecución. Un 429 que se recupera al reintentar no activa el corte. A partir de ahí no se envía ninguna petición más a ese host, tampoco desde la otra zona. Esas entradas quedan como `not_requested: host_throttled`, sin `http_status` porque no hubo respuesta, y la página explica «no se pidió». El corte va por nombre de host: si Open-Meteo compartiera la cuota entre subdominios (`api.`, `ensemble-api.`…), no lo cubriría (UNKNOWN).
- **Si ninguna zona tiene previsión**, el despliegue sigue publicando los observatorios principales («fail open»), pero emite una anotación `::error` y una línea de alerta en el resumen. Así no pasa por un despliegue normal y sin dejar de publicar.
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

Desde el 25-12-2026, `nowcast.py export` hace una petición más por ciclo para la [cota en paralelo](COTA-MALLA-ESTUDIO.md#cálculo-en-paralelo): cuatro columnas de ARPEGE, sin reintentos y después de las fuentes principales.

Solo a mano (`workflow_dispatch`): `a1-ensemble-probe`, `alp-rc4-stations`, `atmos-fields`, `geo05-ax-e2`, `nwp-station-probe` y `temporadas-aemet`. El hub (`src/nowcast_hub.html`) también consulta Open-Meteo desde el navegador de cada visitante, fuera del CI.

**Riesgo observado:** `deploy.yml` se ejecuta en casi cada push a `main`, porque casi todos tocan `src/`, `scripts/` o `tests/`. El 17-12 hubo decenas de fusiones, y cada una lanzó una adquisición completa que compartía la cuota de Open-Meteo con las capturas programadas. Que eso causara el 429 es **SUPUESTO**: Open-Meteo no informa de la cuota consumida.

**Publicación sin cota (28-12-2026, corregido el 2-1-2027).** Dos publicaciones, la del 25-12 a las 14:12 UTC y la del 27-12 a las 22:34 UTC, salieron sin perfiles ni malla de AROME porque Open-Meteo respondió 429 (OBSERVADO en `fuentes` del `core.json` archivado). En la segunda, otras peticiones al mismo servicio, hechas poco después, sí respondieron, así que el límite fue pasajero (SUPUESTO: por minuto). Ahora `deploy.yml` fija `METEO_QUOTA_RETRY_S=65`: el motor del Pirineo espera una vez y repite solo lo que faltó de sus tres fuentes principales (puntos, malla y perfil), primero el perfil. Si `Retry-After` pide más de 65 s se espera eso; si pide más de 120 s, no se repite. Un segundo 429 detiene esos reintentos; la cota en paralelo y el detalle de la atmósfera se piden después, como antes. Un 429 que solo afecte a los bloques opcionales de la malla (norte y oeste) no activa la espera. Ni Render ni el uso local esperan o repiten.

## 3. Pendiente (criterio 3 de #256, que este cambio no cierra)

- **Medición en marcha (18-12).** Los cinco workflows de la tabla cargan `scripts/audit/sitecustomize.py`, que solo se activa si existe `METEO_REQUEST_LOG`. Ese archivo cuenta cada `urlopen` por host mediante el evento de auditoría `urllib.Request`, con los reintentos incluidos. Nunca registra la URL ni sus parámetros, solo el host.
- Al final de cada job, `python3 scripts/request_audit.py summarize` escribe la tabla en el resumen del workflow y una anotación `HTTP requests by host` que se puede leer por la API.
- `python3 scripts/request_audit.py report --days 7` suma esas anotaciones y da el total, el máximo y el p95 de peticiones por hora a `api.open-meteo.com`. Hacen falta 7 días de ejecuciones desde la fusión.
- **Es una cota inferior.** Solo ve `urllib` en procesos Python que cargan `PYTHONPATH`: no ve Node, el `requests` interno de pip, los hijos creados con fork ni `python -I`.
- El criterio 3 pedía «sin reintento en 429». Se ha optado por reintentos acotados que respetan `Retry-After`, más el corte por proveedor, que evita insistir contra una cuota agotada. Si el titular prefiere no reintentar nunca un 429, basta con quitar 429 de `RETRYABLE`.
- Los motores principales (`portinatx_degen.py`, `pirineo*.py`) tienen sus propios clientes y no se han tocado aquí.
- Propuesta, a decidir: que un push a `main` no adquiera datos de nuevo si la última publicación tiene menos de N horas, o agrupar las fusiones (#258).
