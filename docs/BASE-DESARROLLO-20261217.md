# Base para el próximo desarrollo · consolidación del 17-12-2026

> Documento de trabajo, no anuncio de release. Lo **OBSERVADO** se comprobó con la API de GitHub o en el código de `main` (dd22738); lo **SUPUESTO** y lo **UNKNOWN** se marcan. MeteoPortinatx es experimental: nada de esto sustituye a AEMET, Meteocat, SMA, Météo-France ni Protección Civil.

## 1. Estado a 17-12-2026 (OBSERVADO salvo indicación)

| Frente | Estado |
|---|---|
| `main` | dd22738. CI «Unified meteorological regression» en verde. Hoy se fusionaron #237–#245, #251 y #252. |
| Publicación de Pages | **Falló** en dd22738 (run 50138293425): HTTP 429 de Open-Meteo en la zona regional Portinatx (`scripts/build_zones.py:40-44`) abortó el despliegue entero aunque los cores ya estaban exportados. Muchas ejecuciones previas se cancelaron por fusiones en ráfaga. |
| Render | Detrás de `main` en cuanto entra otra fusión; `backend-parity` programado falla a diario desde el 12-12. Su estado HTTP actual no se verificó desde aquí (UNKNOWN). |
| Versión | Antes de este cambio convivían 0.6.0 y 0.6.1 escritas a mano en cinco módulos y tres literales; release declarada 0.6.0 (11-11). Este cambio las unifica (§2). |
| PR abiertos | #246 (A1 replay en sombra), #247 (ALP H10.3, **en conflicto**), #249 (A1 climatología 3 h + Drive), #250 (ALP H10.4, apilado sobre #247). Todos en borrador, 0 revisiones, CI verde sobre una base 35–38 commits antigua. |
| Issues | 18 abiertas, **sin labels ni milestones**. La épica #77 está cerrada pero sus puertas G0–G5 (#142–#147) siguen abiertas. |
| Ciencia | `scientific_skill_calibrated=false`; 0 pares pronóstico-observación puntuables; `archive.yml` se salta porque `ARCHIVE_REPO` está vacío. |

## 2. Unificación de versiones (implementada en este PR)

- **Fuente única:** `src/meteo_version.py` con `PRODUCT_VERSION = "0.7.0-dev"` y `LAST_RELEASE = "0.6.0"`. `nowcast`, `nowcast_backend` (`/healthz`), `pirineo`, `pirineo_meta` y `portinatx_degen` importan de ahí su `VERSION`.
- **`-dev` = sin release.** `RELEASE_STATUS.json` mantiene `release: 0.6.0`, añade `working_version` y `components_at_last_release`, y pone `components` en 0.7.0-dev. **No se tocan** los campos de despliegue (son medidas con fecha).
- **Manifiesto de Pages:** `release` sale de `LAST_RELEASE` y se añade `build_version`. El pie del hub dice «versión de trabajo v0.7.0-dev (última release 0.6.0)».
- **Paquete `.pyz`:** `scripts/build.py` incluye `meteo_version.py`.
- **Guardia:** `tests/test_version_single_source.py` falla si los módulos, `RELEASE_STATUS.json`, el pie del hub o el paquete divergen, o si una versión sin `-dev` no coincide con la última release.
- **Independientes a propósito:** versiones de esquema y contrato (ledger, `KB_VERSION`, sidecars, paquetes de zona, contratos UI-00) y de algoritmos de submódulo (`pirineo_orografia`, `relieve_prevision`). Cambiarlas rompería contratos sin aportar nada.
- **Efecto conocido:** hasta redesplegar Render, `backend-parity` falla también por versión (`/healthz` 0.6.0 frente a 0.7.0-dev). Ya fallaba por commit; el mensaje ahora dice ambas cosas.
- **Pendiente:** declarar la 0.7.0 (quitar `-dev`, etiqueta `v0.7.0`, notas que separen publicado de laboratorio) es **decisión del titular** (N1).

## 3. Decisiones del titular (no las toma ningún agente)

| ID | Decisión | Propuesta |
|---|---|---|
| D1 | Declarar la release 0.7.0 y cuándo | Cuando se cumplan (a)–(c) del milestone «0.7 consolidación» |
| D2 | Política de despliegue de Render (#23) | Elegir entre despliegue tras CI, autodespliegue o paridad solo por release |
| D3 | Destino del almacén duradero y `ARCHIVE_REPO` (N3) | Sin coste y con acceso acotado |
| D4 | Aplicar labels, milestones, reescrituras y cierres de issues | Ver §5; nada se cierra sin evidencia enlazada |
| D5 | Orden de fusión de los PR | §4; congelar laboratorio hasta tener Pages estable |
| D6 | Patrón `pull_request` + `contents: write` (N5) | Auditar antes de fusionar #249 |

## 4. PR abiertos: orden propuesto (siempre tras su revisión independiente)

1. **#246**: rebase o CI sobre `main` actual y revisión estadística (fuga entre entrenamiento y evaluación, denominadores, tope ±2 °C declarado).
2. **#249**: revisión de seguridad de sus workflows (ya ejecutó `publish` con escritura desde el borrador), `run-id` fijo que caducará y decisión sobre Drive y la Release. Actualizar su descripción (dice ir apilado sobre #244, ya fusionado).
3. **#247**: resolver el conflicto (SUPUESTO: `SHA256SUMS.txt`), CI y revisión física de unidades y altura manométrica. Declararlo ilustrativo.
4. **#250**: reapuntar a `main` tras #247, CI y revisión de la histéresis por alguien distinto del autor de #247.

**Recomendación:** no fusionar más laboratorio (ALP, A1) hasta tener dos publicaciones de Pages seguidas en verde.

## 5. Triaje de issues (propuesta, sin aplicar)


Leyenda de la recomendación: MANTENER · REESCRIBIR (alcance) · CERRAR-HECHO · CERRAR-OBSOLETO · FUSIONAR. Cualquier cierre lo propone el titular y lo cierra él.

| # | Título (resumido) | Estado real contra main | Marca | Recomendación | Prio | Labels propuestos | Milestone |
|---|---|---|---|---|---|---|---|
| **248** | Desacoplar Ax y acotar el bloqueo de Pages | **Parcial, casi hecho.** El PR #251 (f8b89b3) independiza Ax en `ax-experimental.yml` y separa las exportaciones con timeouts de 12 y 16 min (`deploy.yml:77,83`). Pages 50117737591 (5809349) terminó en éxito. **Falla después**: 50138293425 (dd22738) por un 429 (T1). Siguen pendientes los criterios 4 (dos publicaciones consecutivas con SHA distinto, verificadas en vivo) y 5 (p95 de edad a 7 días). | OBSERVADO | MANTENER. Añadir al criterio 4 «o un fallo cerrado explicado», y enlazar con N2 sin mezclar los dos asuntos. | P0 | `area:infra` `prio:p0` `tipo:fiabilidad` | 0.7 consolidación |
| **253** | Batimetría: error de decodificación | Sin corregir. `src_bathy()` (`src/portinatx_degen.py:3613-3626`) pasa la respuesta del WCS de EMODnet a `parse_tiff_f32` sin comprobar el content-type ni la longitud; el `unpack` con «H» en `:3560` es el que da «requires a buffer of 2 bytes». Hipótesis: el WCS devolvió XML o HTML de error, o un cuerpo truncado. Está envuelta en `cached_source(...,60*24*30)` (`:3109`). | OBSERVADO (código) / SUPUESTO (causa) | MANTENER. El alcance ya es bueno. | P1 | `area:portinatx` `area:datos-fuentes` `prio:p1` `bug` | 0.7 consolidación |
| **23** | Render sincronizado con main, API y credenciales | **Parcial.** Hubo redespliegues manuales LIVE el 17-12 (comentarios), pero falta el GET HTTP a `/healthz` y `/v1/status` y la paridad vuelve a romperse con cada fusión (T2). El 12-07 la clave de AEMET quedó verificada en `ok`, con caducidad el 2027-02-02 (`RELEASE_STATUS.json`). | OBSERVADO | REESCRIBIR. Dejarla en «política de despliegue de Render y paridad HTTP sostenida» y absorber #18. Criterio: backend-parity programado en verde 3 días seguidos. | P0 | `area:infra` `prio:p0` `tipo:decision-titular` | 0.7 consolidación |
| **18** | Paridad de despliegue y fuente oficial primaria | **Mayoritariamente hecho.** Criterio 1: implementado en `check_backend_parity.py:4,35-57` (PR #148). Criterio 2: AEMET en `ok` el 07-12. Pendientes: criterio 3 (aviso visible «solo MeteoAlarm», sin verificar aquí, UNKNOWN), criterio 4 (decisión sobre EUMETSAT/MTG-LI, que sigue «without key») y criterio 5 (RELEASE_STATUS tras el redespliegue, ver T3). | OBSERVADO / UNKNOWN (crit. 3) | FUSIONAR: la parte de Render va a #23. Reescribir el resto como «decisión EUMETSAT y visibilidad del eje oficial». | P1 | `area:ops` `area:datos-fuentes` `prio:p1` `tipo:decision-titular` | 0.7 consolidación |
| **22** | Edad real de radar HF y PORTUS | **Parcial.** La frescura FRESH/STALE por fuente existe (`portinatx_degen.py:1060,1089`, límites en `:310`) y la UI la muestra (#136, #138). El 07-12 el radar HF salió STALE, no «ok». PORTUS está suspendido cautelarmente (README, `docs/PORTUS-P0-2026-12-16.md`). Se investigan alternativas con CC BY 4.0 (comentarios del 17-12). | OBSERVADO | REESCRIBIR. Proponer como hecha la parte «dato viejo nunca en ok» y dejar abierto «fuente HF/boya sustituta con licencia y QC» (o abrir una issue hija). | P1 | `area:portinatx` `area:datos-fuentes` `prio:p1` | Validación prospectiva |
| **21** | Umbral dBZ frente a QPE con Z–R explícita | **El defecto original está corregido**: `radar_threshold_zr: "marshall_palmer"` (`portinatx_degen.py:245-248`) y el umbral se evalúa solo con esa relación (`:1941`, `:1963`), de modo que ya no se usa `max`. Hay un archivo de pares radar–pluviómetro (#184, #189, #192), pero está inerte. Falta la comparativa contra pluviómetros (n=0). | OBSERVADO | REESCRIBIR como «validar Z–R con pares reales». Depende de N3. | P1 | `area:portinatx` `area:ciencia` `prio:p1` `bloqueado:infra` | Validación prospectiva |
| **8** | Vecindad, comparación marina y cotas N/S | **Casi hecho.** Rótulo «≤30 km» (#136). Pareo PAIRED/NO_COMPARABLE publicado (#148) y endurecido (#197). Haversine con radio (`pirineo.py:281`). Falta un caso PAIRED real en el `core.json` publicado (comentario del titular, 16-12). No he podido comprobarlo: el proxy bloquea la web y el artefacto (UNKNOWN). | OBSERVADO / UNKNOWN | MANTENER hasta que haya evidencia de un ciclo real, y luego proponer CERRAR-HECHO. | P2 | `area:portinatx` `area:pirineo` `area:ciencia` `prio:p2` `tipo:validacion` | 0.7 consolidación |
| **7** | Archivo congelado y verificación fuera de muestra | **Parcial, con mucho avance.** Ledger, CRPS y bloques por episodio (#181, #194) y la línea A1.1–A1.5c más el candidato 3 h (#202–#244). Pero la campaña no ha empezado: 0 pares puntuables, sin almacén duradero real y sin restauración independiente del ledger (README «Verificación científica» y «Persistencia privada»). | OBSERVADO | MANTENER como **épica** del milestone «Validación prospectiva». Partir los criterios 1–6 en hijas, porque la issue es demasiado grande para un sprint. | P0 | `area:a1` `area:ciencia` `prio:p0` `tipo:epica` | Validación prospectiva |
| **10** | Advección y ETA 0–120 min frente a persistencia | **Parcial.** El arnés CSI/FSS con muestras comunes existe (#182, #193). Faltan episodios reales, porque `archive.yml` sale `skipped` (T9). | OBSERVADO | MANTENER. Depende de N3. | P2 | `area:portinatx` `area:ciencia` `prio:p2` `bloqueado:infra` | Validación prospectiva |
| **32** | Rejilla Open-Meteo real y navegador en CI | **Parcial (3 de 6, según el titular el 16-12).** Navegador obligatorio en CI (`ci.yml:34`, Playwright, #52). Sin reintento ante 429 (#183) y series ausentes tratadas como null (#196). Pendientes: respuesta cruda real, móvil real, política de cuota y `freezing_level_height` vacío con AROME HD (#148). | OBSERVADO | REESCRIBIR. Sacar «cuota Open-Meteo» a una política común con N2 y dejar aquí móvil real + AROME. Bajar a P1: el P0 del título ya no refleja el riesgo, porque el MVP está publicado y falla cerrado. | P1 | `area:pirineo` `prio:p1` `tipo:validacion` | 0.7 consolidación |
| **9** | Piloto CNP sin scraping | **Parcial.** Activo con permiso y cita (#104, `permisos/cnp.json`). La política de retención es solo una propuesta (#178, `docs/CNP-PERMISO-20261111.md`). Faltan los metadatos por estación y la corroboración independiente. | OBSERVADO | REESCRIBIR. El título ya no corresponde («sin scraping», cuando ya hay permiso). Alcance nuevo: «aceptar la política de retención + metadatos». | P2 | `area:pirineo` `area:datos-fuentes` `prio:p2` `tipo:decision-titular` | 0.7 consolidación |
| **11** | Experiencias de diez segundos y nichos | **Parcial.** `/decidir/` existe (`docs/DECISION-P0.md`), pero hay 0 de 20 sesiones reales (titular, 16-12). Se solapa con la puerta G5 (#147), que pide QA y usuarios. | OBSERVADO | FUSIONAR en #147 o en el milestone vNext. Las sesiones con usuarios son lo mismo que la validación de G4/G5. Si el titular no quiere fusionarla, MANTENER en P2. | P2 | `area:ux` `prio:p2` `bloqueado:personas` | vNext UI |
| **142** | G0: revisión independiente | **Hecha con veredicto NEEDS WORK**: informe `docs/ux-review/UI-00/REVISION-INDEPENDIENTE.md` (#178), sin P0 y con 5 P1; R-05 refutado (#180). El criterio «informe en repo con PASS / NEEDS WORK» se cumple **en forma**. | OBSERVADO | Proponer CERRAR-HECHO **si el titular acepta** NEEDS WORK como resultado de G0. Si no, MANTENER hasta resolver los 5 P1. | P2 | `area:ux` `prio:p2` `tipo:decision-titular` | vNext UI |
| **143** | G1: tres direcciones y elección | **Entregadas tres direcciones, sin elegir** (#209). Bloqueada en la elección del titular. | OBSERVADO | MANTENER. Solo decide el titular. | P1 (camino crítico de vNext) | `area:ux` `prio:p1` `tipo:decision-titular` | vNext UI |
| **144** | G2: prototipo 2D | No empezado; depende de G1 por regla. | OBSERVADO | MANTENER | P2 | `area:ux` `prio:p2` | vNext UI |
| **145** | G3: 3D y animación | No empezado; depende de G2. | OBSERVADO | MANTENER | P2 | `area:ux` `prio:p2` | vNext UI |
| **146** | G4: datos reales y revisión científica | No empezado; depende de G3. | OBSERVADO | MANTENER | P2 | `area:ux` `area:ciencia` `prio:p2` | vNext UI |
| **147** | G5: QA y aprobación | No empezado; depende de G4. Recibiría #11. | OBSERVADO | MANTENER | P2 | `area:ux` `prio:p2` | vNext UI |

Ninguna issue queda en **CERRAR-OBSOLETO**: todas conservan algún criterio pendiente o verificable.


## 6. Labels y milestones propuestos

### Labels (16 + los 3 por defecto que se reutilizan: `bug`, `documentation`, `enhancement`)

| Grupo | Labels | Uso |
|---|---|---|
| Área (1–2 por issue) | `area:portinatx`, `area:pirineo`, `area:alp`, `area:a1` (ledger y verificación), `area:infra` (Pages, Render, CI), `area:ops` (credenciales, release, estado declarado), `area:datos-fuentes` (proveedores, permisos, telemetría), `area:ciencia` (umbrales, calibración, física), `area:ux` | Filtro por línea de trabajo |
| Prioridad (exactamente 1) | `prio:p0` (bloquea la publicación fiable o la validez científica), `prio:p1` (siguiente sprint), `prio:p2` (backlog) | Vista de sprint |
| Tipo | `tipo:epica`, `tipo:validacion` (exige evidencia real, no sintética), `tipo:decision-titular`, `tipo:fiabilidad`, `tipo:seguridad` | Separa la decisión del código |
| Bloqueo | `bloqueado:titular`, `bloqueado:infra`, `bloqueado:externo` (proveedor o personas) | Evita contar como «en curso» lo que espera a otro |

Simplificación posible: `bloqueado:titular` ≈ `tipo:decision-titular`; quedarse con uno solo si el titular prefiere menos labels.

### Milestones

| Milestone | Contenido | Criterio de cierre medible |
|---|---|---|
| **0.7 consolidación** | #248, #253, #23 (+#18), #32, #8, #9, N1, N2, N4, N5; decidir los PR #246, #247, #249 y #250 | (a) Release **0.7.0** declarada con una sola fuente de versión y una prueba de CI que falle si `src/*.py`, `RELEASE_STATUS.json` y `/healthz` discrepan. (b) backend-parity programado en verde **3 días seguidos**. (c) **≥2 publicaciones de Pages seguidas** con SHA distinto verificadas en vivo, y tasa de éxito del cron de 6 h **medida durante 7 días** con p95 de edad por dominio publicado (el umbral lo fija el titular tras ver la línea base). (d) Un 429 de un módulo complementario no impide publicar los cores (prueba de regresión). (e) 0 PR en borrador sin una decisión registrada. |
| **Validación prospectiva** | #7 (épica), #10, #21, #22, N3 | (a) Almacén duradero provisionado y **restauración independiente demostrada** (run citado). (b) `ARCHIVE_REPO` configurado y `archive.yml` en éxito en ≥10 ejecuciones programadas. (c) ≥20 pares pronóstico-observación exportados e importados de forma reproducible, con motivos de exclusión (criterio 2 de #7). (d) Pares radar–pluviómetro con n>0. (e) Recibo de inicio de la campaña de 90 días. **No** exige skill: exige denominadores reales. |
| **vNext UI (#77)** | #142–#147, #11 | Cada puerta Gk cerrada por su propio criterio, con la decisión del titular registrada en G1 y G5. Cierre: G5 con PASS y aprobación del titular para sustituir la interfaz actual. |

El trabajo ALP (H10.x, RC4) **no tiene milestone propio** en esta propuesta. Si el titular quiere uno, sería un cuarto («ALP gemelo H10»), con cierre en el acoplamiento H10.1–H10.4 y un replay multihora reproducible.


## 7. Issues nuevas propuestas

N1 queda **en parte resuelta por este PR** (fuente única y guardia de CI); falta la declaración de la release y la coherencia del estado de Render.


**N1 · [Ops P1] Declarar la release 0.7.0 y unificar versión y estado declarado**
- **Cuerpo** (redactar en pasado al crearla: la fuente única ya entra con este PR): la última release es la 0.6.0 (11-11) y desde entonces hay 181 PR fusionados (`gh api search/issues`, `is:merged merged:>2026-11-11`, medido el 17-12). `nowcast` y el backend van en 0.6.0, `pirineo`, `pirineo_meta` y `portinatx_degen` en 0.6.1, y los módulos nuevos en 0.1.0. `DECISION-P0.md` aún cita la 0.5.1. Además, RELEASE_STATUS (535c1e4, a 07-12), README (abf9bed) y los comentarios de #23 (f8b89b3) dan commits distintos para Render. No lo cubren ni #23 (despliegue) ni #18 (solo compara `public_api`).
- **Aceptación:** (1) `RELEASE_STATUS.json` es la única fuente; `VERSION` en `src/*` se deriva de él o lo valida una prueba que falle en CI si discrepan. (2) README, RELEASE-NOTES y DECISION-P0 dicen la misma release y fecha, y el estado de Render cita un único run o despliegue con fecha. (3) Hay una política escrita que relaciona las líneas ALP RC/H y A1.x con la versión de producto (si entran o no en la release). (4) Notas de la 0.7.0 que separen lo publicado de lo inerte, en sombra o de laboratorio.
- **Prioridad:** P1 · `area:ops` `prio:p1` · 0.7 consolidación.

**N2 · [Infra P0] Un 429 de Open-Meteo en las zonas regionales no debe bloquear la publicación de Pages**
- **Cuerpo:** el run 50138293425 (dd22738) falló en `scripts/build_zones.py:40-44` con un 429 en `forecast` de la zona Portinatx, después de exportar los cores. Las zonas regionales son complementarias, pero hoy abortan todo el despliegue. Varias capturas NWP lanzadas a mano el mismo día pueden competir por la misma cuota (SUPUESTO, sin medir).
- **Aceptación:** (1) Con un 429 o un fallo de red en un módulo de zona, la zona se publica como `UNKNOWN` con su motivo, o se omite con aviso visible, y **los cores de ambos dominios se publican** si pasan su propia puerta de frescura. Prueba de regresión con un 429 simulado. (2) Ninguna zona se rellena con un dato viejo sin etiqueta. (3) Inventario de los workflows que llaman a Open-Meteo, con su cadencia y su política de reintentos (sin reintento en 429), y medida de las peticiones por hora a partir de los logs de 7 días. (4) El Summary del workflow informa del recuento de 429 por módulo.
- **Prioridad:** P0 · `area:infra` `area:datos-fuentes` `prio:p0` `tipo:fiabilidad` · 0.7 consolidación.

**N3 · [Decisión P0] Desbloquear los datos prospectivos: `ARCHIVE_REPO` y el almacén duradero**
- **Cuerpo:** #7, #10 y #21 se paran en lo mismo: `archive.yml:21` exige `vars.ARCHIVE_REPO` (vacío, ejecuciones `skipped` del 13 al 17-12), y el almacén privado duradero del ledger no tiene restauración independiente demostrada. El código está; falta la decisión y la provisión.
- **Aceptación:** (1) Decisión del titular registrada (destino, coste 0 y quién tiene acceso). (2) `archive.yml` en éxito en ≥10 ejecuciones programadas. (3) Una restauración independiente del ledger A1 desde un runner limpio, con el run citado. (4) Primer recuento real de pares (≥1) en `bias.n` de radar–pluviómetro y en el ledger, publicado con su denominador.
- **Prioridad:** P0 · `area:a1` `area:infra` `prio:p0` `tipo:decision-titular` · Validación prospectiva.

**N4 · [Infra P1] Integrar sin conflictos sistemáticos en SHA256SUMS ni ráfagas de fusiones**
- **Cuerpo:** 43 commits desde el 10-12 son de reconciliación del manifiesto. #247 está en conflicto y los PR abiertos van entre 35 y 38 commits por detrás. Las fusiones seguidas cancelan las publicaciones de Pages en cola.
- **Aceptación:** (1) Propuesta escrita y elegida por el titular: cola de fusión, regenerar el manifiesto en un job posterior a la fusión, o ventana de fusiones. (2) Durante 2 semanas, ≤1 commit de reconciliación del manifiesto por PR fusionado (medido con `git log`). (3) Que una fusión no deje main con `integrity --check` en rojo (CI en main verde tras cada fusión).
- **Prioridad:** P1 · `area:infra` `prio:p1` · 0.7 consolidación.

**N5 · [Seguridad P1] Auditar los workflows con `contents: write` disparados por PR y los artefactos fijados por `run-id`**
- **Cuerpo:** cinco workflows de main combinan `pull_request` con `contents: write` (`a1-climatology-publish`, `a1-climatology-review`, `a1-ensemble-archive`, `a1-mf-matching`, `nwp-station-archive`) y tres fijan `run-id`, cuyo artefacto caduca. El PR #249 añade otro con el mismo patrón y ya publicó desde el borrador. Es el riesgo R01 de `ALP-RELEASE-AUDIT-RC1.md`.
- **Aceptación:** (1) Informe de un agente de la división `security/` con un veredicto por workflow. (2) Ningún job con write se ejecuta en `pull_request`, salvo una excepción justificada y firmada por el titular. (3) Ningún `run-id` fijo sin copia permanente verificada (Release o Drive con hash). (4) Los secretos OAuth solo en jobs de `main` o `workflow_dispatch`.
- **Prioridad:** P1 · `area:infra` `prio:p1` `tipo:seguridad` · 0.7 consolidación.

(No se propone una sexta issue: la épica #77 basta con reabrirla o convertirla en milestone, ver T5.)


## 8. Criterios de «base lista»

1. Una sola versión de producto comprobable (`git grep "VERSION = \"0.6"` sin resultados en `src/`) y una guardia en CI. **Cumplido por este PR.**
2. Estado declarado separado del desplegado, con fecha en cada medida.
3. CI en verde sin tests saltados; `backend-parity` en verde o con su fallo asociado a #23 y el riesgo aceptado por el titular.
4. Las 18 issues con prioridad, área y milestone; cada P0 con un «hecho cuando» verificable.
5. Los 4 PR con una decisión registrada (fusionar tras revisión, rehacer o cerrar).
6. Al menos una publicación de Pages en éxito en `main` después del 429 del 17-12.

## 9. Sprint propuesto

1. N2: que un 429 no tumbe Pages (P0, M).
2. D2 dentro de #23 (P0, S).
3. D3 / N3: almacén duradero (S, decisión).
4. Cerrar N1 con la declaración de la 0.7.0 (P1, S).
5. #253 batimetría (P1, S–M).
6. N5 antes de fusionar #249.

Fuera de este sprint: H10.3/H10.4, puertas G2–G5 y módulos A1 nuevos.

## Límites

- No se verificó por HTTP la web pública, el artefacto de Pages ni Render: el proxy de esta sesión los bloquea. #8 (caso PAIRED) y #18 (criterio 3) quedan UNKNOWN.
- La causa del error de batimetría (#253) y la competencia por cuota entre workflows son SUPUESTOS.
- Las prioridades son juicio documentado, no RICE con datos de uso: no hay datos de usuarios reales.
- Elaborado con tres agentes en solo lectura (versiones, triaje, aseguramiento) y verificación independiente; los hallazgos que sostienen la conclusión (429 en `build_zones.py`, #247 en conflicto, #77 cerrada, workflows con escritura) se comprobaron aparte.
