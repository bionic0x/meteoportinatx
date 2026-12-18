# Seguridad de los workflows de GitHub Actions (#259)

> Auditoría en solo lectura del 18-12-2026 sobre `main` @ 3d9a345 (66 workflows y ejecuciones reales vía API). Los hallazgos que sostienen la conclusión se comprobaron aparte: los 6 workflows con escritura disparados por PR, las dos inyecciones y la caducidad de los artefactos fijados. Nombres de secretos, nunca valores.

## Estado de los hallazgos

| ID | Estado |
|---|---|
| H05 (inyección de `github.head_ref` en `alp-dashboard.yml`) | **Corregido en este PR**: pasa como variable de entorno |
| H06 (entrada libre `inputs.period` en `sidecar-era5land.yml`, job con clave) | **Corregido en este PR**: variable de entorno y validación `YYYY-YYYY` |
| H04 (18 `run-id` fijos; los artefactos caducan el **16-01-2027**) | **Urgente, con fecha.** Copiar con hash las semillas ALP antes del 10-01-2027 |
| H01–H03 (escritura desde `pull_request`, filtros sorteables, `main` sin protección) | Decisión del titular: reglas de rama y entorno protegido |
| H07, H08, H09, H10, H11, H12 | Pendientes. Ver el informe |


- **Perfil adoptado:** `security/security-appsec-engineer` (Ante/NEXUS): modelo de amenazas por frontera de confianza, distinción «arreglar antes de fusionar» vs «endurecer cuando se pueda», clasificación por explotabilidad y no solo por gravedad teórica.
- **Objeto:** los 66 workflows de `.github/workflows/` en `origin/main` @ `3d9a345` (18-12-2026), scripts de publicación A1 y ejecuciones reales vía `gh api` (GET).
- **No-objeto:** no se leyeron los ajustes de Actions, entornos, colaboradores ni secretos del repositorio (el proxy devuelve 403 en esas rutas) → todo lo que dependa de ellos es **UNKNOWN**. No se modificó nada.
- **Las líneas** se refieren a `git show origin/main:.github/workflows/<archivo>`.

## 0. Contexto que condiciona el riesgo (OBSERVADO salvo indicación)

| Hecho | Evidencia | Consecuencia |
|---|---|---|
| Repo **público**, `allow_forking: true` | `gh api repos/bionic0x/meteoportinatx` | Cualquiera puede abrir PR desde fork. |
| `main` **sin protección** de rama y **sin rulesets** | `branches/main/protection` → 404 «Branch not protected»; `rulesets` → `[]` | Un `GITHUB_TOKEN` con `contents: write` puede empujar a `main`, crear etiquetas y Releases sin revisión. |
| 0 ejecuciones `pull_request` desde forks entre las ~1000 más recientes | paginado `actions/runs?event=pull_request` (10×100), filtro `head_repository != bionic0x/meteoportinatx` → vacío | Hoy todo el tráfico de PR es del titular (`bionic0x`). |
| No hay `pull_request_target`, `workflow_run` ni `issue_comment` | grep sobre los 66 archivos | Se descarta la clase de ataque más grave («pwn request»). |
| Colaboradores con escritura, política de aprobación de forks, permisos por defecto del token | API 403 | **UNKNOWN**. |

**Modelo de amenaza honesto.** En `pull_request` desde **fork**, GitHub entrega un `GITHUB_TOKEN` de solo lectura (ignora `contents: write`) y **no** pasa secretos → los forks no pueden publicar ni robar claves (riesgo **teórico**). El riesgo **real** está en PR desde **rama del mismo repo**: ahí el token sí recibe `contents: write` y los secretos sí se pasan, y — clave — **el YAML que se ejecuta es el de la rama del PR**, no el de `main`. Los filtros `if:` (rama, actor, `head.repo.full_name`) los puede borrar el propio autor del PR. Hoy ese autor solo puede ser alguien con escritura (el titular y quien tenga acceso, UNKNOWN), así que el riesgo actual es sobre todo de **integridad y procedencia** (publicar artefactos «inmutables» desde código no revisado, etiquetas sobre `main` sin protección) y de **escalada si algún día hay otro colaborador o un agente con permisos de push**.

## 1. Tabla por workflow

Leyenda de veredicto: **OK** (sin escritura ni secretos en PR o acotado correctamente) · **RIESGO** (endurecer) · **ALTO** (incumple un criterio de aceptación de #259 y se ha ejecutado).

### 1a. Workflows con escritura disparados por `pull_request` (núcleo de #259)

| Workflow | Disparadores | Permisos del job de escritura | Secretos | Filtro del job | Ejecutado con escritura desde PR | Veredicto |
|---|---|---|---|---|---|---|
| `a1-climatology-3h-publish.yml` | `pull_request`(paths), `workflow_dispatch` | `publish`: `contents: write` (l.19-20) | `github.token` | l.16: repo + (dispatch **y** `ref==main`) o (PR mismo repo + `head.ref==feat/a1-durable-climatology-3h-drive` + actor/autor == owner) | **Sí**: 3 runs (50115447622, 50115659194, 50160867009), `publish=success` — es el de PR #249 (ya fusionado) | **ALTO** |
| `a1-climatology-publish.yml` | `pull_request`, `workflow_dispatch` | `publish`: `contents: write` (l.19-20) | `github.token` | l.16: dispatch **desde cualquier rama** o PR mismo repo + rama `feat/a1-climatology-durable-candidate` + owner | **Sí**: 50082355701 | **ALTO** |
| `a1-climatology-review.yml` | `pull_request`, `workflow_dispatch` | `publish` (needs `review`): `contents: write` (l.50-51) | `github.token` | l.17 en `review`; `publish` hereda por `needs` (si `review` se salta, `publish` también) | **Sí**: 5 runs (p. ej. 50083045808, 50087998198), `publish=success` | **ALTO** |
| `a1-ensemble-archive.yml` | `pull_request`, `workflow_dispatch`, `schedule` | `publish`: `contents: write` (l.63-64) | `github.token` | l.18 en `prepare`; dispatch sin `ref==main` | **Sí**: 50111046076, 50111994077 | **ALTO** |
| `a1-mf-matching.yml` | `pull_request`, `workflow_dispatch`, `schedule` | `publish`: `contents: write` (l.61-62) | `github.token` | l.25: 5 ramas permitidas + owner; dispatch sin `ref==main` | **Sí**: 10 runs (50032767405 … 50112947230) | **ALTO** |
| `nwp-station-archive.yml` | `pull_request`, `workflow_dispatch`, `schedule` | `publish`: `contents: write` (l.55-56) | `github.token` | l.20: 2 ramas + owner; dispatch sin `ref==main` | **Sí**: 50030990706, 50037875599 | **ALTO** |

Las 10 ramas permitidas en esos filtros **siguen existiendo** en el remoto (`git ls-remote`): reabrir un PR desde ellas o empujar a una con PR abierto vuelve a publicar. Lo que publican: `POST /repos/.../releases` (crea etiqueta + Release prerelease) y sube assets (`scripts/a1_*_publish.py`, `a1_mf_matching.py:387-391`, `nwp_station_archive.py:215-224`). Los scripts rechazan sobrescribir un asset existente («immutable … conflict»), lo que limita el daño a **añadir** contenido, no a reemplazarlo.

### 1b. Workflows con secretos (no PR, o PR acotado)

| Workflow | Disparadores | Permisos | Secretos (nombre) | Acotación | Veredicto |
|---|---|---|---|---|---|
| `a1-drive-recurrent.yml` | PR, push main, schedule, dispatch | read | `GDRIVE_CLIENT_ID/SECRET/REFRESH_TOKEN/FOLDER_ID` | l.34/57: repo + `ref==main` + `event!=pull_request` + var | OK (riesgo de rama mismo-repo, ver H03) |
| `a1-drive-seed.yml` | PR, push main, dispatch | read | `GDRIVE_*` | l.33/56: igual | OK (ídem) |
| `ledger-drive-probe.yml` | push main, dispatch | read | `GDRIVE_*` | l.16: repo + `ref==main` + var | OK |
| `alp-operate.yml` | schedule, dispatch | read + `actions: read` | `GDRIVE_*` | `ref==main` + vars; comentario «Deliberately no PR trigger with OAuth secrets» | OK (H04 por semilla caducable) |
| `archive-gdrive.yml` | schedule, dispatch | read + `issues: write` | `GDRIVE_*` | l.31: `workflow_dispatch` **sin** `ref==main` | RIESGO |
| `archive-gdrive-verify.yml` | schedule, dispatch | read + `issues: write` | `GDRIVE_*` | l.17: solo var, **sin** `ref==main` | RIESGO |
| `nwp-capture.yml` | schedule, dispatch | `capture`: `contents: write`; `evo`/`relanzar`: `actions: write` | `GDRIVE_*` (l.85…) | l.36: `workflow_dispatch` **sin** `ref==main` | RIESGO |
| `archive.yml`, `archive-verify.yml` | schedule, dispatch | read | `ARCHIVE_TOKEN` | var `ARCHIVE_REPO`, sin `ref==main` | RIESGO bajo |
| `deploy.yml` | push main, dispatch, schedule | `pages: write`, `id-token: write` (nivel workflow) | `AEMET_API_KEY`, `METEOFRANCE_API_KEY` (env de job, l.43-44) | entorno `github-pages` (política de ramas UNKNOWN) | OK / UNKNOWN |
| `credential-expiry.yml` | dispatch, schedule | read | `AEMET_API_KEY`, `METEOFRANCE_API_KEY` | — | OK |
| `meteofrance-probe.yml` | dispatch | read | `METEOFRANCE_API_KEY` | — | OK |
| `era5-700-sondeo.yml` | dispatch, schedule | `publica`: `contents: write` sin clave (l.89) → `git push -f origin datos/era5-700` (l.105) | `CDSAPI_KEY` (job `descarga`) | separación clave/escritura correcta | OK (H07: pip sin fijar) |
| `era5-700-earthlens-sombra.yml`, `sidecar-era5land.yml` | dispatch | read | `CDSAPI_KEY` | — | OK (H06 inyección en sidecar) |
| `pares-radar-pluviometro.yml` | schedule, dispatch | `contents: write` (l.26), push a `datos/radar-pluviometro` | `GITHUB_TOKEN` | var | OK |
| `temporadas-aemet.yml` | dispatch, **pull_request** | read | `AEMET_API_KEY` (l.31, solo un paso) | l.19: `head.repo.full_name == github.repository` | RIESGO (clave en PR mismo-repo; 8 runs desde PR, p. ej. 49433044487) |

### 1c. Resto (solo lectura, sin secretos) — OK

`a1-climatology-3h`, `a1-climatology`, `a1-ensemble-probe`, `alp-aerialways`, `alp-dashboard`*, `alp-exposure-extended`, `alp-exposure`, `alp-fgc-probe`, `alp-microclimate`, `alp-opening`, `alp-operate-smoke`, `alp-rc4-audit`, `alp-rc4-stations`, `alp-refresh`, `alp-reports`, `alp-resort-history`, `alp-resource-constraints`, `alp-sector-optimization`, `alp-ski-calendar`, `alp-snowmaking-control`, `alp-snowmaking`, `alp-snowpack-validation`, `alp-snowpack`, `alp-surface-energy`, `alp-terrain`, `alp-validation`, `alp-wind`, `alp-xema`, `atmos-fields`, `ax-experimental`, `backend-parity`, `ci`, `geo05-ax-e2`, `lab-preview`, `ledger-a1-evidence`, `ledger-a1-sheet-review`, `nwp-archivo-auditoria`, `nwp-evolucion`, `nwp-proveedores`, `nwp-station-probe`, `nwp-station-residual`, `osm-snow-cannons`, `portus-catalog-probe`. Todos `contents: read` (algunos `actions: read` para descargar artefactos). *`alp-dashboard` tiene H05 (inyección de `head_ref`). Varios dependen de artefactos con `run-id` fijo (H04).

## 2. Hallazgos

| ID | Sev. | Hallazgo | Evidencia | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| **H01** | **P1** | 6 workflows (no 5: se suma el de PR #249) ejecutan un job con `contents: write` en `pull_request` y **lo han hecho**: 23 ejecuciones desde PR con conclusión `success`; en las 15 cuyos jobs se inspeccionaron, `publish=success` en todas, creando Releases/etiquetas desde código no fusionado. Incumple el criterio (2) de #259. | §1a; jobs de los runs listados (`actions/runs/<id>/jobs`) | OBSERVADO | Quitar `pull_request` de los jobs de escritura: dejar en PR solo un job de prueba en seco (`--dry-run`, `contents: read`) y publicar solo con `workflow_dispatch` + `if: github.ref == 'refs/heads/main'` (o `push` a `main`). Mover la escritura a un **entorno** (`environment: archivo-a1`) con regla de rama `main` y revisor requerido = titular, que es el único control que el autor del PR no puede borrar editando el YAML. | M |
| **H02** | **P1** | Los filtros `if:` de rama/actor/`head.repo` **no son un control de seguridad** frente a ramas del mismo repo: en `pull_request` el workflow se lee del merge del PR, así que el autor puede editarlos. Sí bastan frente a forks, pero eso ya lo garantiza GitHub (token de solo lectura, sin secretos). | p. ej. `a1-mf-matching.yml:25`, `nwp-station-archive.yml:20` | OBSERVADO (comportamiento documentado de GitHub) | Igual que H01: control en entorno protegido o en `main`. Borrar las 10 ramas `feat/a1-*`/`feat/forecast-ledger-a1-*` ya fusionadas. | S |
| **H03** | **P1** | `main` sin protección ni rulesets: cualquier token `contents: write` (incluidos los de H01 y `nwp-capture`) puede empujar a `main` o mover etiquetas. Multiplica el impacto de H01. | `branches/main/protection` → 404; `rulesets` → `[]` | OBSERVADO | Ruleset sobre `main`: PR obligatorio, sin force-push, sin borrado; ruleset de etiquetas `archivo-*` sin borrado ni actualización. Decisión del titular. | S |
| **H04** | **P1** | 31 referencias a artefactos por `run-id` fijo (18 runs distintos) + `actions/artifacts/17089773516` en `alp-operate*.yml:49/35`. **Todos caducan el 2027-01-16** (29 días). A1 tiene copia en Releases (`archivo-a1-climatologia*`, `archivo-a1-ensemble-2026-12`); **ALP no tiene ninguna Release** y solo 6 de 15 digests ALP están anotados en `docs/`. Tras esa fecha fallarán 15 workflows ALP (14 de PR/dispatch más el `bootstrap` de `alp-operate`) y será imposible re-hacer `bootstrap` de `alp-operate`. Incumple el criterio (3). | `grep run-id`; `actions/runs/<id>/artifacts` → `expires_at=2027-01-16`; `releases` sin etiquetas `alp*`; digests buscados con `git grep` | OBSERVADO | Antes del 10-01-2027: publicar cada artefacto ALP semilla en una Release `archivo-alp-semillas-2026-12` (o Drive) con `SHA256SUMS`, apuntar los workflows a esa Release y verificar hash al descargar (como ya hace `alp-operate.yml:50`). Para A1, cambiar `download-artifact run-id` por descarga de la Release con hash. | M |
| **H05** | P2 | Inyección de expresión: `${{ github.head_ref }}` interpolado en `run:`. El nombre de rama lo elige quien crea la rama; Git admite `$`, `(`, `)` y `` ` ``. Limitado a ramas del mismo repo (filtro `head.repo` del job) y job de solo lectura. | `alp-dashboard.yml:103` | OBSERVADO | `env: HEAD_REF: ${{ github.head_ref }}` y `if [ "$HEAD_REF" = ... ]`. | S |
| **H06** | P2 | Entrada de `workflow_dispatch` tipo cadena interpolada en `run:`: `--period "${{ inputs.period }}"`. Solo quien puede lanzar el workflow (escritura), en un job con `CDSAPI_KEY`. Las booleanas de `lab-preview.yml:32-33` son de tipo `boolean` (riesgo nulo). | `sidecar-era5land.yml:32` | OBSERVADO | Pasar por `env:` y validar `^[0-9]{4}-[0-9]{4}$`. | S |
| **H07** | P2 | Secretos OAuth de Drive accesibles por `workflow_dispatch` lanzado **desde cualquier rama** (con YAML/scripts modificados en esa rama). El criterio (4) lo admite literalmente, pero la buena práctica es exigir `main`. `alp-operate`, `a1-drive-*` y `ledger-drive-probe` ya lo exigen. | `archive-gdrive.yml:31`, `archive-gdrive-verify.yml:17`, `nwp-capture.yml:36` (y `archive*.yml` con `ARCHIVE_TOKEN`) | OBSERVADO | Añadir `github.ref == 'refs/heads/main'` al `if:` y, mejor, `environment: drive` con regla de rama `main`. | S |
| **H08** | P2 | `AEMET_API_KEY` se pasa en `pull_request` de ramas del mismo repo (8 ejecuciones). Desde forks no llega (riesgo teórico); desde una rama propia, la clave queda al alcance del código del PR. Clave gratuita y revocable, impacto bajo. | `temporadas-aemet.yml:19,31` | OBSERVADO | Restringir el paso con la clave a `workflow_dispatch` en `main`; en PR, usar datos cacheados o saltar. | S |
| **H09** | P2 | Acciones fijadas a etiqueta mayor (`@v4`, `@v5`), no a SHA. **Todas son de primera parte (`actions/*`)**; no hay acciones de terceros. Riesgo de cadena de suministro bajo pero no nulo (etiquetas mutables). No existe `.github/dependabot.yml`. | 297 `uses:` contados, 11 acciones distintas, todas `actions/*` | OBSERVADO | Fijar a SHA con comentario de versión y añadir Dependabot `github-actions` semanal para mantenerlos. Prioridad en los jobs con escritura/secretos (`deploy`, `nwp-capture`, A1 publish). | S |
| **H10** | P2 | Dependencias pip sin versión en jobs que alimentan publicaciones o usan claves: `era5-700-sondeo.yml:58` (`ecmwf-datastores-client>=0.4 netCDF4 numpy`, job con `CDSAPI_KEY`), `nwp-station-archive.yml:34` y `nwp-station-residual.yml:22` (`numpy scipy rasterio`), `sidecar-era5land.yml:28` (`cdsapi`). | líneas citadas | OBSERVADO | Fijar versiones (idealmente `--require-hashes` con un `requirements-*.txt`). | S |
| **H11** | P2 | `deploy.yml` concede `pages: write` e `id-token: write` a nivel de workflow y expone `AEMET_API_KEY`/`METEOFRANCE_API_KEY` en el `env` de todo el job (también a pasos de terceros como `actions/cache`). La política de ramas del entorno `github-pages` no se pudo leer. | `deploy.yml:19-21,43-44` | OBSERVADO / política UNKNOWN | Mover permisos al job y las claves solo al paso de exportación; confirmar en Ajustes que `github-pages` solo admite `main`. | S |
| **H12** | info | Buenas prácticas ya presentes: `persist-credentials: false` en los checkout de jobs con escritura, permisos por defecto `contents: read`, separación clave/escritura en `era5-700-sondeo`, comprobación SHA-256 de la semilla en `alp-operate.yml:50`, scripts A1 que rechazan sobrescribir assets. | citado | OBSERVADO | Mantener. | — |

## 3. Riesgo real vs teórico

- **Real (ya ocurrido):** H01 — 23 publicaciones en Releases desde PR, todas del titular desde ramas propias. No hay indicio de abuso; el problema es de **procedencia** (lo «inmutable» nació de código sin fusionar) y de **precedente**.
- **Real con fecha:** H04 — rotura de los workflows ALP y del `bootstrap` de `alp-operate` el **2027-01-16**.
- **Condicional (aparece si se añade un colaborador, una app o un agente con push):** H02, H03, H07, H08, H05.
- **Teórico (forks):** cubierto por GitHub: token de solo lectura y sin secretos en `pull_request` desde fork; no hay `pull_request_target`. Solo cambiaría si se activa «Send write tokens / secrets to workflows from fork pull requests» (ajuste UNKNOWN).

## 4. Plan propuesto (orden)

1. **H04** antes del 10-01-2027: copia permanente con hash de las semillas ALP y migración de las descargas.
2. **H01+H02**: quitar escritura de `pull_request` en los 6 workflows (dispatch en `main` + entorno protegido); borrar las 10 ramas fusionadas.
3. **H03**: ruleset de `main` y de etiquetas `archivo-*` (decisión del titular).
4. **H07/H08/H11**: `ref == main` o entornos para secretos.
5. **H05/H06/H09/H10**: endurecimiento rápido en un único PR.

## 5. Límites y no cubierto

- No leídos (403): entornos, colaboradores, nombres de secretos del repo, permisos por defecto del token y política de forks. Verificar en Ajustes → Actions y Ajustes → Environments.
- No se auditó el contenido completo de los scripts Python que reciben el token (solo las llamadas de escritura).
- No se revisaron PR abiertos (15) por si añaden workflows nuevos con el mismo patrón.
- Esto es un análisis estático más una muestra de ejecuciones; no es una prueba de penetración.
