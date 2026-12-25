# Diseño: ledger oficial en Drive (#257)

> 25-12-2026. **Borrador de diseño, no implementación.** Nada de lo descrito está activo, ninguna credencial se ha tocado y Drive no se ha leído (es inaccesible desde el entorno de desarrollo). Proyecto experimental: un ledger no es un aviso ni demuestra habilidad predictiva. **OBSERVADO** = comprobado en el código, en los workflows o en la API de GitHub; **SUPUESTO** y **UNKNOWN** se marcan. Elaborado con tres agentes en solo lectura (ingeniería, seguridad y aseguramiento); lo que sostiene las conclusiones lo comprobé aparte y un verificador independiente (testing-reality-checker) lo contrastó con `origin/main`: dio NEEDS WORK, y sus correcciones están aplicadas en esta versión.

## 1. Decisión y hallazgo principal

El titular decidió el 25-12 que **Drive es el archivo oficial** (comentario en #257). Detalles sin precisar: carpeta del ledger, quién tiene acceso, coste (sin verificar) y destino de `archive.yml`.

**Hallazgo principal: no hay ningún escritor automático del ledger oficial visible en el repositorio, ni con Drive ni con el repositorio privado.** No puedo ver desde aquí una unidad systemd ni un equipo del titular. Los criterios de #257 y del gate #500 suponían que `archive.yml` era el almacén del ledger, pero no lo es.
- `archive.yml` archiva **instantáneas de lo publicado** (`scripts/archive_snapshot.py`), no el ledger. Sigue `skipped` porque `vars.ARCHIVE_REPO` está vacío. CLOUD-03 ya replica ese tipo de instantáneas en Drive. (OBSERVADO, `archive.yml`).
- Ningún workflow define `METEO_LEDGER` (0 coincidencias en `.github/`), y `ledger_shadow.record` devuelve «DESACTIVADO» sin esa variable (`ledger_shadow.py:126-128` y `:166-168`). Los únicos llamadores son `nowcast.py:121` y `pirineo.py:1646`. El único ciclo previsto es una plantilla systemd (`scripts/systemd/meteo-forensic.service:7`, con `METEO_LEDGER=/PATH/TO/...`); que no esté instalada es SUPUESTO.
- Elegir Drive no sustituye una pieza que existiera: **el escritor es nuevo en cualquier opción.**

## 2. Lo que hay y lo que bloquea (OBSERVADO salvo indicación)

| Pieza | Estado |
|---|---|
| `scripts/ledger_drive_backup.py` | Se niega a ejecutarse en CI (`GITHUB_ACTIONS`, l. 344). `ALLOWED` solo admite pronósticos `open-meteo-forecast` (l. 27): **sin observaciones no puede haber ningún par**. El esquema incremental guarda un objeto por fichero y no escala (SUPUESTO sobre el volumen). |
| Ledger A1 (esquema 2) | Sin escritor automático; `Ledger.pairs()` salta las observaciones de otro esquema y cuenta los pronósticos A1 como `A1_PENDING_MATCHING_CONTRACT` (`forecast_ledger.py:742-757`). Hay que definir cuál es «el ledger oficial A1». |
| `a1-drive-recurrent` y `archive-gdrive` | Copias de capturas públicas e instantáneas, no el ledger. Desde el 23-12 hasta el 25-12 por la tarde: 9 y 8 ejecuciones programadas, todas en verde, frente a unas 22 y 11 esperadas por sus crons (`49 */3` y `58 */6`): unas 3 al día cada una, frente a 8 y 4. Que el cron de Actions pierda ejecuciones es una inferencia. |
| Campaña | Exige cobertura horaria ≥ 0,8 (`--min-coverage`, `FORECAST-LEDGER-P0.md:92,140`), hueco máximo de 48 h y ≥ 10 días con pares. Con solo el cron de Actions es improbable alcanzarla (SUPUESTO). |
| Directorio del ledger en Drive | Vacío el 20-12 según el titular; no re-comprobado. |

## 3. Diseño propuesto

Workflow nuevo `ledger-official.yml` más `scripts/ledger_official_cycle.py` (stdlib):

1. **contract** (sin secreto): pruebas de contrato y comprobación de que no hay `pull_request`, `DELETE` ni `${{ }}` en `run:`.
2. **write** (entorno `ledger-official`, solo `main`): restaurar el último ancla desde Drive → `verify` → relectura de la cabeza → emitir el ciclo (`forensic_cycle.run`) → subir un **segmento inmutable** nombrado por su SHA-256 → relectura de tamaño y SHA → ancla al final con `prev_anchor_sha256`. `genesis` solo por `workflow_dispatch` humano, para que un listado vacío no bifurque la cadena.
3. **verify** (job distinto, runner limpio, solo desde Drive, credencial de lectura): reconstruye el ledger, comprueba SHA/tamaño/CRC/JSON y `verify`, y calcula pares y denominador. Si algo falla, `n_pares = UNKNOWN`, **nunca 0**. **Reutiliza lo que ya existe** en vez de escribir un verificador nuevo: `scripts/ledger_restore_drill.py --source <copia restaurada>` restaura desde una copia externa y compara `verify`, `score` (con las exclusiones) y el SHA-256 del bundle, y rechaza orígenes con enlaces simbólicos o que comparten dispositivo con el ledger; `ledger_campaign.campaign_status` da el estado y los contadores.
4. **anchor** (sin Drive): publica el hash de la cabeza fuera de Drive (etiqueta o Release `archivo-ledger-ancla-*`).
5. **alert**: abre una issue si Drive falla (`UNKNOWN_DRIVE`) o si la cadena se rompe.

- Prefijo propio `ledger/official-v1/`, carpeta y credencial propias (ver §5).
- Concurrencia propia (`ledger-official-writer`, sin cancelar el que está en curso), distinta de `archive-gdrive`. Ningún otro workflow escribe en `official-v1`.
- Cadencia: lo que permita el cron de Actions, sin afirmar cada 6 h. Un disparador externo solo con decisión y credencial del titular.
- Pendientes de código (P1): los marcadores de idempotencia (`shadow_last_forecast_hour.txt`, `pirineo_last_*`) no se respaldan y se duplicaría la hora en curso tras restaurar; `forensic_cycle` solo cubre Portinatx, no Pirineo, que es donde hay QC PASS.

| Cambio | Esfuerzo |
|---|---|
| `ledger_official_cycle.py` (solo el ciclo de escritura; la verificación reutiliza `ledger_restore_drill.py` y `campaign_status`) | M–L |
| `ledger-official.yml` | M |
| Tests (contrato, cadena, restauración, fallo de Drive) | M |
| Ampliar `ALLOWED` a observaciones (decisión de licencia) | S |
| `createdTime` de Drive en `archive_store.stat` | S |
| Marcadores de idempotencia y Pirineo | S–M |

## 4. Seguridad: requisitos mínimos

- **S02, P0 (OBSERVADO):** `main` no tiene protección de ramas. El único ruleset activo cubre solo la rama `li-cloud-actions-anchor-v1`. Quien pueda escribir en `main` puede editar el escritor y ejecutarlo con el secreto. Es el hallazgo H03 de #259.
- **S01, P0:** 98 workflows hacen referencia a `GDRIVE_REFRESH_TOKEN`; **33 de ellos (34 %) lo leen desde un job con `environment:` y 65 no** (recuento con `yaml.safe_load` sobre los 432 archivos de `.github/workflows`, por el verificador). Que esos 65 lean un secreto de repositorio es SUPUESTO, porque la API de secretos devuelve 403. Un push a una rama nueva con su propio workflow podría leerlo.
- **S03, P0:** el alcance `drive.file` permite borrar o sobrescribir el ledger **y también sus copias**, que comparten aplicación y credencial. Drive no ofrece «solo añadir»: la inmutabilidad **se detecta, no se impone**. Hace falta una **aplicación OAuth propia** además de carpeta y credencial: `drive.file` se concede por aplicación y no por carpeta, así que una credencial nueva de la misma aplicación no aísla nada (SUPUESTO sobre el modelo de permisos de Google).
- **S04, P1:** la cadena del journal es SHA-256 sin clave y el tiempo sale del reloj del runner; no hay protección contra reversión ni sello temporal independiente (reconocido en `LEDGER-DRIVE.md:13`). Se podría rehacer la cadena y retrodatar pronósticos. Mitigación: anclar la cabeza fuera de Drive y una firma offline del titular.
- **S05, P1:** los recibos por identificador pueden sustituirse enviándolos a la papelera y recreándolos; los objetos nombrados por SHA-256 delatan la sustitución al leerlos.
- Requisitos del workflow: solo `schedule` y `workflow_dispatch`; `contents: read` y escritura únicamente en `anchor`; entorno con política de ramas; acciones fijadas a SHA; dependencias fijadas; sin `${{ }}` en `run:`.

## 5. Criterios: texto propuesto (para que lo apruebe el titular)

**#257, criterio 2.** ≥ 10 ejecuciones programadas reales **consecutivas** del escritor del ledger oficial en Drive (`event=schedule`, modo real, sin huecos fallidos ni `skipped`, con los run IDs listados). Cada una con ancla previa leída de Drive, tamaño y SHA-256 del proveedor iguales a los locales, relectura posterior y `verify` VERIFICADA con registros monótonos. Un corte reinicia la racha. No se afirma cadencia de 6 h.

**#257, criterio 3.** Un job distinto del productor, en runner limpio, solo desde Drive y con credencial de lectura, restaura el ledger y comprueba SHA, tamaño, CRC, JSON y `verify`, con los mismos `journal_seq`, cabeza y `n_pares` que el productor. Se repite ≥ 24 h después con el manifiesto previo encadenado y se cita el run. **No valen** CLOUD-03, la copia de A1 ni la carpeta «pruebas».

**#257, criterio 4.** ≥ 1 par con su denominador es un **hito de infraestructura**, no evidencia de habilidad. **No permite afirmar «archivo duradero verificado»**, que sigue exigiendo 20 pares restaurados desde copia externa con los mismos hashes (`DECISION-FORENSE-QC-Y-ALMACEN.md`, l. 12) y un recibo con `mismo_dispositivo: false` (`FORECAST-LEDGER-P0.md:69`). La campaña mantiene su listón (≥ 20 observaciones distintas en ≥ 10 días).

**Cambio de decisión que debe constar.** Este diseño modifica la decisión del 11-11 (`DECISION-FORENSE-QC-Y-ALMACEN.md`: repositorio privado exclusivo y segunda copia cifrada en un equipo del propietario) por la del titular del 25-12 (Drive). Si no se mantiene la segunda copia independiente, Drive es un punto único de fallo.

**#500:** el punto «`archive.yml` (repo privado) sigue skipped» de su cuerpo sale del gate (no figura en `ACEPTACION-0.7.0.md`, que habría que revisar aparte). CLOUD-03 y A1 quedan como evidencia complementaria separada. Debe constar que el titular cambió el listón el 25-12.

## 6. Qué es un «par» y su denominador

**Ya está implementado y probado**: `Ledger.pairs()` aplica los siete motivos de exclusión (`forecast_ledger.py:742-781`, todos con prueba en `test_forecast_ledger.py` y `test_forecast_ledger_a1.py`) y `ledger_campaign.independent_observations` cuenta una sola vez las ventanas solapadas (`test_ledger_campaign.py:294`). Lo que sigue describe esas reglas, no una nueva. Lo que no existe es el escritor que alimente el ledger oficial con observaciones.

Cuenta como par una emisión **congelada antes de `valid_from`** (según la marca del ledger, no solo el reloj declarado), con la misma identidad, la misma ventana exacta y ≤ 3 km de **una única** observación con QC PASS (si hay varias se excluye como `AMBIGUOUS_MULTIPLE_OBSERVATIONS` y nunca se elige una; las ventanas solapadas cuentan una sola vez, `forecast_ledger.py:765,779-781`), madura (`PENDING_VALID_WINDOW` mientras no), con hashes y recibo tras restaurar y deduplicada (varios modelos contra una observación cuentan 1).

**No cuenta:** observaciones usadas para inicializar, hindcast o importados sin atestar, sintéticos (#503), `MATCHED_EXPERIMENTAL` de MF hasta que estén en el ledger oficial, QC UNKNOWN (PORTUS), pares sin trazabilidad, copias de A1 o de CLOUD-03 y SWE inferido.

**Denominador publicado:** emisiones, ventanas únicas, `NOT_MATURE`, excluidas por motivo, pares y cobertura, por variable, estación, plazo y episodio. `NOT_MATURE` va a pendientes, no a cero. Sin cifra observada de radar–pluviómetro es UNKNOWN, y UNKNOWN no es 0. No se da IC con menos de 10 bloques.

## 7. Decisiones del titular

1. **Carpeta y credencial propias del ledger** (un `GDRIVE_LEDGER_FOLDER_ID` nuevo): sin ellas no se puede aislar S03.
2. **Ruleset de `main` y de las etiquetas `archivo-*`** (S02, #259).
3. **Qué es «el ledger oficial A1»:** el esquema 1 (pronósticos) tiene motor pero no escritor; el esquema 2 no tiene escritor.
4. **Ampliar `ALLOWED` a observaciones:** decisión de licencia y procedencia. Sin ella el denominador de pares es 0 por construcción.
5. **Escribir el ledger desde un runner de repositorio público:** hoy el script lo prohíbe expresamente.
6. **Entorno con revisor** (bloquea el cron) **o desatendido solo `main`.**
7. **Ancla fuera de Drive** y firma offline periódica; **segunda copia independiente** (si no, Drive es punto único de fallo).
8. **Recibo `COMPLETADO` desde Drive:** hoy exige una copia externa en otro dispositivo; no relajarlo por inercia.
9. **Destino de `archive.yml`:** dejarlo inerte, desactivarlo o retirarlo.
10. **Disparador externo** si el cron de Actions no alcanza la cobertura de la campaña.
11. **Aprobar los textos del §5.**

## 8. Orden propuesto

1. El titular aprueba textos y decide 1–4.
2. PR en borrador, reversible: la **guardia de contrato** (#905), que impide que el workflow nazca inseguro. Los tests de «par» y el verificador de restauración ya existen y no se duplican. **Sin escritura real.**
3. El titular habilita credencial y entorno y lanza `genesis`.
4. Racha de ≥ 10 ejecuciones programadas.
5. Restauración limpia dos veces, con ≥ 24 h entre ambas.
6. Primer recuento de pares.

**Condiciones para salir de Drive** (volver al repositorio privado u otro destino): ≥ 2 fallos de restauración o una cadena rota sin explicar, alteración o pérdida detectadas, revocación o cuota que impida escribir, `drive.file` que bloquee la restauración, coste distinto de 0 o una decisión del titular.

## 9. Límites y discrepancias

- **No cubierto:** contenido real de Drive, secretos y entornos (403), permisos reales de la carpeta y colaboradores, estado de la pantalla de consentimiento OAuth (los tokens pueden caducar a los 7 días en modo de prueba, UNKNOWN). Análisis estático, no prueba de penetración.
- El agente de seguridad recomienda que el ledger oficial y sus copias no compartan credencial; el de ingeniería asume el patrón de `a1-drive-recurrent` (misma credencial). Se resuelve con la decisión 1.
- Las estimaciones de volumen (~10^5 ficheros a 90 días con un objeto por fichero) y de cobertura son **SUPUESTOS** del agente de ingeniería.
- Un perfil escrito no es una capacidad medida: nada de esto se ha ejecutado.
