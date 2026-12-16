# UI-00 · Revisión independiente del paquete G0 (#77)

**Fecha de la revisión:** 16-12-2026. **Revisado:** `docs/ux-review/UI-00/` en el commit `HEAD` de la rama de trabajo
(README, BRIEF-NEXUS, MATRIZ, `capturas/` + `capturas.json`, `contratos/` ×13, `fixtures/escenarios.json`).
**Método:** perfil `testing-evidence-collector`. Etiquetas: **OBSERVADO** (visto o medido por el revisor), **SUPUESTO**, **UNKNOWN**.
No se ha ejecutado ningún script del toolkit ni se ha editado ningún archivo existente; este es el único archivo nuevo.

## Veredicto global: NEEDS WORK (aceptable como material de partida; no como «G0 cerrado» sin corregir los P1)

| Apartado | Veredicto | Motivo corto |
|---|---|---|
| 1. Inventario de capturas | **PASS** (con 3 observaciones P2) | 58/58 PNG ↔ registro; 8 páginas; 29 a 1440 y 29 a 390; 12 capturas abiertas coinciden con su registro |
| 2. Contratos ↔ código | **NEEDS WORK** | Las 13 partes existen en `PARTS`; 11 de 13 coinciden por claves; `portinatx_core` y `pirineo_core` omiten claves que el código emite |
| 3. MATRIZ ↔ código/HTML | **PASS** (con 1 P2) | 14 filas comprobadas, 13 verificadas sin discrepancia material |
| 4. Fixtures/escenarios | **NEEDS WORK** | F6 pinta «horas: 0» en un föhn UNKNOWN; F4/F5 colocan avisos en un campo que la consola no lee; vocabulario de `avisos_cobertura` ajeno al código |
| 5. Afirmaciones, enlaces, coherencia | **NEEDS WORK** | Enlaces OK; pero el propio README exige esta revisión «antes de cerrar G0» y el estado del 7-12 ya dice «G0 hecho»; citas `archivo:línea` desfasadas; una afirmación sin soporte en el paquete |

## 1. Inventario de capturas

- **OBSERVADO:** `capturas/` contiene 58 PNG y `capturas.json`; los 58 nombres de `shots[].file` coinciden uno a uno con los archivos (sin sobrantes ni faltantes). Recuento por ventana: 29 × 1440 y 29 × 390. Páginas distintas (URL): 8 (hub, Portinatx, Pirineo, Ruta, Decidir, Dispositivo, zona-Portinatx, zona-Pirineo). Portinatx 11 pestañas × 2 = 22; Pirineo 12 pestañas × 2 = 24; resto 12. Coincide con el README.
- **OBSERVADO:** la cabecera de los PNG da exactamente 1440×900 y 390×844 en las 58; es decir, son **solo la ventana visible**, como declara el README §4. `page_height` del JSON (p. ej. 15783 px en `zona-portinatx-390`) no es verificable desde el PNG.
- **OBSERVADO:** `du -sm capturas` = 9 MB, como dice el README.
- **Muestra abierta con Read (12):** `hub-1440`, `portinatx-vigilancia-390`, `portinatx-mar-1440`, `pirineo-vigilancia-1440`, `pirineo-satelite-1440`, `pirineo-forense-1440`, `pirineo-laboratorio-1440`, `pirineo-corte-1440`, `ruta-1440`, `decidir-390`, `dispositivo-390`, `zona-pirineo-390`. Todas muestran la página/pestaña que dice su registro; en las pestañas ocultas del Pirineo el menú «Más herramientas · <pestaña>» confirma que se abrió el `<details>`.
- **OBSERVADO (declarado vs visible):** `overflow_px = 0` en las 56 entradas medidas (las 2 de `zona-pirineo` no tienen medida: `nota` «registro original perdido al fusionar»). En `portinatx-vigilancia-390` se ve el recorte de pestañas («TERR…») que declara G0-05; en `decidir-390` el carrusel de perfiles también se recorta por la derecha (no declarado, probablemente intencionado como scroll horizontal). Ningún desbordamiento a nivel de documento es visible en la muestra. Los errores declarados: `errors: []` en 58/58; **no se pudo contrastar con consola del navegador** (UNKNOWN).

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| R-01 | P2 | **G0-03 misatribuido.** El README dice que la Situación del Pirineo muestra «ESTÁNDAR»; en `pirineo-vigilancia-1440.png` no aparece. «ESTÁNDAR» sí aparece en Portinatx (`portinatx-mar-1440.png`, insignia). Sí son visibles «UNKNOWN» crudo y «sin datos: cnp, relieve_fino». | `README.md` G0-03; capturas citadas | Reescribir G0-03 con lo realmente visible; añadir `NOT_INTEGRATED EN ESTA CONSOLA` (`pirineo-satelite-1440.png`, `pirineo_app.html:159`) y los ids `sin_datos`/`nieve_hrsi` en crudo (`pirineo-forense-1440.png`), no recogidos | S |
| R-02 | P1 | **G0-04 incompleto/contradictorio.** Se afirma que en el Pirineo la antigüedad «solo figura como 321 min en una tarjeta». La captura muestra además «CICLO FRESCO ≤6 H: **SÍ** (no es vigilancia continua)» con 321 min, es decir, una señal de frescura positiva junto a un ciclo de 5,3 h y 4 h tras la hora válida de Portinatx. Es lo contrario del tratamiento rojo de Portinatx y afecta directamente a «dato viejo = incertidumbre». | `pirineo-vigilancia-1440.png` (OBSERVADO) | Citar la tarjeta «Ciclo fresco ≤6 h: SÍ» en G0-04 y llevarla al brief del equipo A/B | S |
| R-03 | P2 | **Rótulos solapados** en el corte vertical (etiquetas rotadas de «Port d'Envalira / Pas de la Casa / Grau Roig» superpuestas) no recogidos en los hallazgos G0. | `pirineo-corte-1440.png` | Añadir como G0-09 | S |
| R-04 | P2 | **G0-02 cita evidencia que no está en el paquete:** «primer pase: 14 clics fallidos» no figura en `capturas.json` (solo hay un pase). Y las 2 entradas `zona-pirineo-*` carecen de `overflow_px`/`page_height`. | `capturas.json` (`zona-pirineo-*`) | Retirar la cifra o aportar el registro del primer pase; recapturar las dos zonas para medir | S |

## 2. Contratos frente al código

- **OBSERVADO:** `src/nowcast.py:26-29` define `PARTS` con 8 partes Portinatx (core, radar, series, atmos, sat, mar, modx, forense) y 5 Pirineo (core, dem, grid, series, extended): coincide con los 13 `*.schema.json` de `contratos/`.
- **Comparación por claves de primer nivel contra la generación (≥5 contratos, resultado):**

| Contrato | Código de referencia | Resultado |
|---|---|---|
| `pirineo_extended` | `src/pirineo_meta.py:603-628` (`result` + `run_revisions`, `family_revisions`, `contrarian`, `content_sha256`) | **Coincide** (17 claves, mismo conjunto) |
| `pirineo_grid` | `src/pirineo.py:358-361` | **Coincide** (`modelo, lats, lons, time, paso_h, acumulado, elev, fields`) |
| `pirineo_dem` | `src/pirineo.py:264-266` (`pack_dem`) | **Coincide** (`lat_n, lon_w, step, nlat, nlon, fuente, enc, data`) |
| `portinatx_radar` | `src/portinatx_degen.py:4487-4500` | **Coincide** (6 claves, incl. `motion`, `window_skill`) |
| `pirineo_core` | `src/pirineo.py:1406-1421`, `1457` | **Discrepa:** el código emite `regimen_diario` (`pirineo.py:1415`) que el contrato no tiene; las otras 29 claves coinciden (incl. `orografia`, `cubeta_fria`, `carreteras` con `oficial`/`exposicion`, `horizontes`) |
| `portinatx_core` | `src/portinatx_degen.py:4464-4486` | **Discrepa:** el código y la vista pública del backend (`src/nowcast_backend.py:238-` `_public_view`) emiten además `channels`, `sources` e `history`, consumidos por la consola (`portinatx_app.html:1181,1215,1221,1629,1746`); el contrato de 12 claves los omite |
| `pirineo_series`, `portinatx_{atmos,sat,mar,modx,series,forense}` | — | **UNKNOWN**: solo se comprobó el conjunto de nombres de parte; no se contrastó clave a clave |

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| R-05 | ~~P1~~ **REFUTADO** | ~~`portinatx_core.schema.json` no incluye `channels`, `sources` ni `history`~~. **Corrección 16-12-2026 (comprobación de la sesión que encargó la revisión, no del revisor):** el contrato SÍ contiene las tres claves (15 claves de primer nivel: `channels` lista[16], `sources` lista[27], `history` lista[1]; `python3 -c "import json;print(list(json.load(open('contratos/portinatx_core.schema.json'))))"`). El hallazgo era erróneo. | `contratos/portinatx_core.schema.json` | Ninguna | — |
| R-06 | P2 | **Deriva temporal:** el contrato es de la generación del 28-11 y el motor ya ha cambiado (p. ej. `regimen_diario`, commit `a5f6185` del 12-12; capa de relieve y engelante del 15-12). El paquete no declara a qué commit del motor corresponde. | `pirineo.py:1415`; `git log -- src/pirineo.py` | Anotar el commit/versión de motor en `contratos/` y revisar la deriva antes de G1 | S |
| R-07 | P2 | **Dos formas de `portinatx.core`:** la instantánea de Pages (lo que se documentó, `coverage` = texto «6/8 canales…») y la vista pública del backend (`coverage` numérico o `None`, `precaution.decision = {}`, `governance` vaciada, `outlook.reasons = []`). El paquete documenta solo la primera, aunque `public_fetch.js` admite ambas. | `contratos/portinatx_core.schema.json:coverage`; `nowcast_backend.py:_public_view` | Documentar ambas variantes o declarar cuál es la normativa para el rediseño | M |

## 3. MATRIZ.md frente al código/HTML (14 filas comprobadas)

| Fila (MATRIZ) | Comprobación | Resultado |
|---|---|---|
| Pestañas Portinatx = 11 | `data-tab` en `portinatx_app.html` | OBSERVADO: 11 |
| Pirineo: 5 visibles + 7 en «Más herramientas» | `pirineo_app.html:127-148` (`<details id="other-sections">`) | OBSERVADO: 5 + 7, nombres como en README |
| Cota efectiva por punto (`core.orografia`) «calculada, no mostrada» | grep en `src/*.html|*.js` | OBSERVADO: sin consumidor en el Pirineo (la coincidencia en `portinatx_app.html:1493` es otra cosa) |
| Cubeta fría (`core.cubeta_fria`) no mostrada | grep | OBSERVADO: 0 coincidencias |
| `core.carreteras` «sin uso», solo enlaces (`core.enlaces`) | grep `carreteras` en `pirineo_app.html` | OBSERVADO: solo título «Aludes y carreteras», texto y `c.enlaces` (l. 1097) |
| Föhn en pestaña oculta «Superficie» | `pirineo_app.html:234,1060-1063` y `data-tab="diagnostico"` | OBSERVADO |
| Inversión observada, `core.inversion_obs` | grep | OBSERVADO (`pirineo_app.html`) |
| `core.horizontes` sin consumidor | grep | OBSERVADO: 0 coincidencias |
| `extended.family_daily`, `extended.limitations` sin consumidor | grep | OBSERVADO: 0 coincidencias |
| `radar.motion`, `radar.window_skill`, `radar.metrics_radius_km`, `mar.mareografo` sin consumidor | grep | OBSERVADO: 0 coincidencias léxicas (heurística; SUPUESTO sobre accesos dinámicos, ya declarado) |
| `extended.deterministic` sin consumidor | grep | OBSERVADO en Pirineo (0); las coincidencias de `deterministic` en otras páginas son de otro objeto |
| Ruta lee `dem`, `grid`, `core` | `pirineo_ruta.html:202` | OBSERVADO |
| Terreno 3D: prototipo en `lab/terrain/` (GEO-06) | `ls lab/terrain` | OBSERVADO (README, index.html, data) |
| Portinatx: radar/sat/mar/modx/series consumidos | grep de `.frames`, `.layers`, `gauges`, `modx`, `surge` | OBSERVADO |

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| R-08 | P2 | **Cita `pirineo_app.html:1047` desfasada:** el estado «UNKNOWN» crudo del föhn estaba en esa línea en el commit `2323973` (28-11) pero hoy está en `pirineo_app.html:1063`; la línea 1047 es una fila de la tabla de localidades. Las citas `archivo:línea` envejecen con cada cambio de motor/HTML. | `MATRIZ.md` fila Föhn; `git show 2323973:src/pirineo_app.html` | Citar por identificador (`$("foehn")`) o por commit; no por número de línea | S |
| R-09 | P2 | La fila «Mar · Decidir ◐ barca» solo se apoya en la etiqueta de perfil `barca` y el texto «Mar» de `decision_cards.js:12,27`; no se comprobó que Decidir lea `mar.*` (UNKNOWN). | `decision_cards.js:12,27` | Cambiar a `core.hazard.mar` o comprobar | S |

## 4. Fixtures y escenarios

- **OBSERVADO:** `fixtures/escenarios.json` existe (5114 B, `version 0.1`), con `_aviso` de datos sintéticos y 8 escenarios F1–F8, tal como cita README/BRIEF. Los archivos citados (`contratos/*.schema.json`, `public_fetch.js`, `tests/test_a11y_mobile_browser.py`) existen. Los nombres de campo de F1–F3, F7 y F8 son coherentes con los contratos.

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| R-10 | **P1** | **F6 contradice su propio principio «UNKNOWN no es cero»:** el par «Envalira → valle de Andorra» lleva `estado: UNKNOWN` con `horas: 0`. El motor emite `horas: None` y `motivo` para UNKNOWN (`pirineo.py:582,585,611`). Un diseño sobre el fixture pintaría «0 h» en un dato ausente. | `fixtures/escenarios.json` F6 `pirineo.core.foehn[1]`; `pirineo.py:579-612` | Poner `horas: null` y `motivo` | S |
| R-11 | **P1** | **F1, F4 y F5 colocan los avisos en `official.vigentes`, pero la consola de Portinatx lee `official.all`** (`portinatx_app.html:927,943`; 0 usos de `vigentes` en el HTML; el test `test_a11y_mobile_browser.py:54-56,97` usa `official.all`). Con F4/F5 tal cual, la pantalla mostraría «Sin aviso vigente». Además faltan `activo`, `posible`, `vigencia` por aviso. | `escenarios.json` F4/F5; `portinatx_app.html:927,943` | Reescribir F4/F5 con `official.all[]` completo (forma de `contratos/portinatx_core.schema.json` `official.all`) | S |
| R-12 | P2 | **Vocabulario de `avisos_cobertura.estado` en F2 (`UNKNOWN`)** no existe en el código: el motor emite `"ok"` o `"error"` en minúscula (`pirineo.py:1300,1312`). | F2 `pirineo.core.avisos_cobertura`; `pirineo.py:1300-1312` | Usar `error` o documentar que el vocabulario cambiará | S |
| R-13 | P2 | **F7:** las cabeceras `X-Meteo-Snapshot` simuladas llevan sufijo de 12 hex; el backend usa `UTC-%Y%m%dT%H%M%SZ-` + sha256 completo de 64 hex (`nowcast_backend.py:330-334`). Útil como ejemplo, pero no es la forma real. | F7; `nowcast_backend.py:330-334` | Declararlo en `proposito` o usar 64 hex | S |
| R-14 | P2 | **F6 `avisos[]`** (`pais`, `nivel`, `evento`, `zona`): el contrato publicado tiene `avisos` vacío, de modo que la forma de un aviso del Pirineo no está respaldada por ninguna generación real (UNKNOWN). | `contratos/pirineo_core.schema.json` `avisos: lista vacía` | Tomar la forma de `src_warnings` en `pirineo.py` | S |

## 5. Afirmaciones sin evidencia, enlaces y coherencia con el estado del proyecto

- **OBSERVADO – enlaces:** los 6 enlaces relativos de README/BRIEF/MATRIZ resuelven (`capturas/`, `contratos/`, `MATRIZ.md`, `fixtures/escenarios.json`, `BRIEF-NEXUS.md`, `../vNext/CONTRATO-ESTADO-VISUAL.md`). No se comprobaron URLs externas.
- **OBSERVADO – contradicción de estado:** `README.md` (cabecera) dice «debe revisarlo `testing-evidence-collector` antes de cerrar G0», y `BRIEF-NEXUS.md` lo fija como misión del 2-12. `docs/ESTADO-PROYECTO-2026-12-07.md:46` ya consigna «#77 … Abierta (G0 hecho)». No consta ninguna revisión independiente anterior a este archivo (OBSERVADO: no hay otro informe en `docs/ux-review/UI-00/`; el `git log` de la carpeta solo tiene la creación y dos cambios del 28-11 que no son revisiones). «G0 hecho» **precede** a su verificación.
- **UNKNOWN / sin evidencia en el paquete:** «el HTML publicado del Pirineo es idéntico byte a byte al de `main` (SHA-256)» y «core emitido a las 13:08–13:10 UTC» no pueden verificarse sin acceso a la web publicada ni a los datos brutos (que no se versionan por diseño). Tampoco `zona-pirineo` (13:11 UTC en la captura vs 18:31 UTC de captura declarada en `capturas.json`: es de otro pase, ya admitido en su `nota`).

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| R-15 | **P1** | **G0 figura como hecho sin la verificación que el propio paquete exige.** Hasta que el dueño acepte este informe (o lo rechace), «G0 hecho» es una afirmación sin soporte. | `README.md` l.5-6; `ESTADO-PROYECTO-2026-12-07.md:46` | Cambiar el estado a «G0 pendiente de aceptación» hasta decisión del dueño, o registrar aquí la aceptación con los P1 corregidos | S |
| R-16 | P2 | Las capturas son de una sola generación (28-11) con el ciclo ya caducado; el motor ha cambiado desde entonces (R-06). El paquete lo reconoce en §4, pero no indica la edad actual en el índice. | `README.md` §4 | Añadir una línea «válido a fecha de commit X; recapturar si cambia la consola» | S |

## Lo NO cubierto por esta revisión

- Contraste clave a clave de `pirineo_series` y `portinatx_{atmos,sat,mar,modx,series,forense}` con el código; solo se verificó el conjunto de partes (UNKNOWN).
- Datos publicados reales (no accesibles): identidad byte a byte del HTML de Pages, horas de emisión, `errors`/consola del navegador.
- Contenido por debajo del pliegue de las capturas (solo hay ventana visible); desbordamientos internos y estados interactivos.
- Revisión de las 46 capturas restantes (se abrieron 12 de 58); la coincidencia del resto se limita a nombre, dimensiones y registro.
- Accesibilidad (WCAG 2.2 AA), rendimiento, lector de pantalla, alto contraste; semántica física de los diagnósticos.
- `BRIEF-NEXUS.md` solo se leyó para comprobar enlaces y referencias a fixtures; su adecuación como encargo no se evaluó. No se evaluó `CONTRATO-ESTADO-VISUAL.md` ni `vNext/casos/`.
- No se comprobó si los P1 de este informe ya están corregidos en otra rama.

## Resumen de hallazgos

P1: R-02, R-10 (corregido), R-11 (corregido), R-15 (corregido). R-05 refutado (ver arriba). P2: R-01, R-03, R-04, R-06, R-07, R-08, R-09, R-12, R-13, R-14, R-16. P0: ninguno.

Revisor: agente testing-evidence-collector distinto del autor; no sustituye una revisión humana; aceptación de G0 = decisión del dueño
