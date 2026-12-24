# NWP-05: captura prospectiva congelada de pronósticos

**Estado (30-11-2026):** implementada y probada **en simulación**. La captura real depende del almacenamiento
persistente (CLOUD-03, `docs/DATA-PERSIST.md` §7). Nada de esto entra en el motor, en la web ni en los pesos.

## 1. Qué se congela

Por **modelo × emisión**, un fichero `capturas/<pista>/<modelo>/…/<clave>.json.gz` con:

| Bloque | Contenido |
|---|---|
| `original` | Respuesta de Open-Meteo **sin tocar**, con su SHA-256 y tamaño. Incluye todos los miembros, horas válidas, coordenadas y cota devueltas, y unidades. Basta para reproducir cualquier cálculo |
| `tiempos` | `inicializacion_utc` y su estado (`OK`, `UNVERIFIED`, `INCOHERENTE`, `MIXTO`; ver NWP-06 y §3.1), con `inicializacion_componentes` e `inicializacion_motivo` en deterministas y perfiles, `captura_utc` (reloj del sistema), `descarga_utc`, primera y última hora válida. **La hora de descarga nunca se toma como ciclo** |
| `puntos` | Coordenadas y cota **pedidas** frente a las **devueltas** por el proveedor |
| `variables_presentes` / `variables_ausentes` | T, Td, HR, presión en superficie, precipitación, nieve, viento, racha y dirección. Una serie entera a `null` cuenta como **ausente** (UNKNOWN), no como 0 |
| `derivados.tw_c` | Tw psicrométrica por miembro y hora. Usa la presión en superficie del miembro si existe y, si no, la estándar de la cota, y declara cuál. Sin Td ni HR, Tw queda ausente |

Puntos: las 6 estaciones de esquí del dominio oriental, con base y cima (12 puntos, `pirineo_meta.STATIONS`).
Horizonte: 10 días.

## 2. Pistas separadas

| Pista | Modelos |
|---|---|
| `operacional` | Ensembles de la mezcla publicada (IFS ENS, GEFS, ICON-EU-EPS) y deterministas institucionales (IFS, GFS, ICON-EU, AROME HD) |
| `experimental` | Sombra (AIFS ENS, AIGEFS, GEPS, MOGREPS-G) y deterministas IA (AIFS single) |

No hay modelos compartidos entre pistas (lo comprueba una prueba), y cada fichero declara su pista y se verifica
que está en su carpeta.

## 3. Reglas de integridad

- **Solo prospectiva:** se pide la emisión vigente; la hora de captura sale del reloj y no se puede fijar por
  argumento. No se usa la API de emisiones anteriores.
- **TARDIO:** si el ciclo verificado tiene más de 36 h al capturar, no se guarda. Un ciclo posterior a la captura
  es un error.
- **Clave idempotente:** con el ciclo verificado, `AAAA/MM/DD/HHMMZ`. Sin verificar, `sin-ciclo/<primera
  válida>_<SHA-256[:12]>`.
- **Sin sobrescritura:** si la misma clave llega con el mismo original, se omite. Si llega con otro, es
  **CONFLICTO**: se registra y se conserva el primero.
- **Índice por ejecución** (`indice/<captura>.json`, escritura exclusiva): SHA-256 de cada fichero y resultado
  por modelo (`escrito`, `omitido`, `tardio`, `CONFLICTO` o `UNKNOWN`). `verify` lo comprueba todo.
- **Cortesía con el servicio:** 4 s entre peticiones y reintentos ante 429/5xx (15, 45 y 90 s). Uso no comercial.

### 3.1 Ciclo de deterministas y perfiles (15-12-2026)

Antes solo los ensembles tenían ciclo verificado: los deterministas y los perfiles caían siempre en `sin-ciclo/` y
NWP-EVO los excluía. Ahora `nwp_capture.py` lee el `meta.json` de cada componente en `api.open-meteo.com`
(`COMPONENTES_DET`), con hasta 3 intentos:

- **Antes y después de la descarga.** `meta.json` dice cuál es la última pasada en el momento de la consulta, no a
  cuál pertenece la respuesta ya bajada. Si la inicialización cambia entre las dos lecturas, el ciclo queda
  `UNVERIFIED` (motivo «una pasada nueva entró durante la descarga»). Lo mismo se comprueba ahora en los ensembles.
- **Modelos «seamless»** (mezcla de varios modelos): solo son `OK` si todos sus componentes comparten
  inicialización; si no, `MIXTO`, con cada componente en `inicializacion_componentes`. La composición de cada
  seamless es SUPUESTA, según la documentación de Open-Meteo.
- Sin `meta.json` legible: `UNVERIFIED`. Un ciclo de más de 2 días antes del primer dato, o posterior a la descarga:
  `INCOHERENTE`. Solo `OK` sirve como clave de ciclo; el resto sigue en `sin-ciclo/`.

**Captura real de prueba (15-12-2026, ~18 UTC, OBSERVADO):**

| Ciclo | Modelos |
|---|---|
| `OK` | ECMWF IFS (06Z), ICON-EU (15Z), AROME-France HD (12Z), AIFS (12Z), perfil ECMWF IFS 0,25° (06Z), perfil Météo-France seamless (sus 4 componentes a 12Z) |
| `MIXTO` | GFS seamless (0,11° a 12Z y 0,25° a 06Z), ICON seamless (D2 y EU a 15Z, global a 12Z) |
| `UNVERIFIED` | GFS operacional: una lectura de `meta.json` falló por el proxy de la sesión de prueba |

`MIXTO` es un resultado honesto, no un fallo: mientras un componente ya está en el ciclo nuevo y otro no, la
respuesta mezcla pasadas. En el ciclo siguiente puede salir `OK`.

En la práctica los perfiles seamless salen casi siempre `MIXTO` (sus componentes publican a horas distintas): de
los perfiles, solo el de ECMWF IFS 0,25° (un único componente) da un ciclo `OK` fiable.

**Robustez tras la revisión (15-12-2026):**

- Cada lectura de `meta.json` tiene un tiempo máximo de 10 s y la captura entera un presupuesto de 300 s **gastados
  en esas lecturas** (`PRESUPUESTO_META_S`), no del reloj de la captura, que incluye las descargas de datos.
  Agotado, cada lectura restante falla en el acto, sin reintentos ni esperas, y el modelo queda `UNVERIFIED`.
- La lectura de `meta.json` de los ensembles después de la descarga también reintenta (hasta 3 veces).

**Primera captura real programable (15-12-2026, 23:25 UTC, OBSERVADO).** Subida a la release `archivo-nwp-2026-12`.
El presupuesto contaba entonces desde el inicio de la captura (10,7 min en total): hacia el minuto 5 se agotó y
todos los modelos siguientes (desde AROME HD) quedaron `UNVERIFIED` con «meta.json ilegible». `OK`: IFS 12Z,
GFS seamless 12Z, ICON-EU 18Z y GEFS. El IFS ENS quedó `UNVERIFIED` por una única lectura fallida sin reintento.
Corregido tras esa captura.
- Si la hora de modificación (`last_run_modification_time`) cambia durante la descarga, el ciclo queda
  `UNVERIFIED` («el proveedor modificó la pasada durante la descarga»).
- La misma pasada bajada dos veces solo difiere en `generationtime_ms`: si el resto del contenido coincide, el
  registro se omite en vez de chocar con el que ya existe.
- En la subida a Drive o a disco, si la ruta ya existe con otros bytes se compara el original:
  - mismo contenido (repetir un ciclo cambia la hora de captura): `equivalente`, vale lo ya archivado;
  - contenido distinto: `revision`, se guarda aparte como `<clave>.rev-<huella>.json.gz`;
  - si no se puede comparar: `CONFLICTO`, el resto sigue subiendo y la ejecución termina en rojo.
- El índice archivado declara la ruta y el SHA-256 de lo que hay **en el archivo**, y anota en `archivo` cada caso
  (`resultados[].ruta` conserva la ruta original de la captura).
  Los índices subidos a Drive antes de este cambio pueden no coincidir con sus ficheros; no se corrigen, porque el
  archivo no se sobrescribe. Las Releases no se ven afectadas.

## 4. Primera captura real en local (30-11-2026, 13:50 UTC, solo prueba)

| Modelo | Resultado | Ciclo | Ausentes |
|---|---|---|---|
| IFS ENS | escrito, 1,3 MB | OK | — |
| GEFS | escrito, 0,8 MB | UNVERIFIED (sin meta.json) | — |
| ICON-EU-EPS | escrito, 0,4 MB | **INCOHERENTE** | **Td y HR** |
| AIGEFS | escrito, 0,4 MB | OK | **Td y HR**, racha |
| GEPS | escrito, 0,5 MB | OK | racha |
| MOGREPS-G | escrito, 0,5 MB | OK | — |
| AIFS ENS y deterministas | UNKNOWN (429 o corte) | — | — |

Los fallos se debieron a peticiones demasiado seguidas, y llevaron a añadir la pausa y los reintentos. Tamaño
estimado: unos **4–6 MB por ejecución**, es decir, ~20 MB/día con 4 ejecuciones y ~7 GB/año. Cabe en 15 GB, pero
la retención la decide el titular.

## 4 bis. Perfiles verticales (F1)

Pista `perfiles`, separada de `operacional` y `experimental`, para no perder inversiones al reducir a cota con
un gradiente fijo.
- **Modelos** (deterministas que sirven niveles de presión en Open-Meteo; comprobado el 2-dic-2026):
  - `ecmwf_ifs025`, `ncep_gfs_seamless`, `icon_seamless` y `meteofrance_seamless`;
  - `ecmwf_ifs` (HRES 9 km) **no** sirve niveles y queda fuera;
  - ICON-EU llega a ~139 h; el resto de horas lo cubre la mezcla `icon_seamless`.
- **Variables:**
  - superficie: T y Td a 2 m, HR, presión en superficie y a nivel del mar, viento a 10 m y precipitación;
  - por nivel (1000, 925, 850, 800, 750, 700, 650, 600 y 500 hPa): T, HR, viento (velocidad y dirección) y altura geopotencial.
- **Sin reducción a cota:** `elevation=nan`. El proveedor devuelve la **superficie real del modelo**, que se guarda
  en `perfil.superficie_modelo_m` por punto. Un nivel cuya altura geopotencial quede por debajo de esa superficie
  está extrapolado por el proveedor y no debe usarse.
- **Prueba real** (run de simulación del 1-dic, 23:35 UTC):
  - ECMWF IFS 0,25°, GFS e ICON escritos;
  - faltan algunos niveles (p. ej. la altura geopotencial a 650 hPa en ECMWF e ICON), declarados como ausentes;
  - Météo-France cayó por un *timeout* de lectura, que ahora se reintenta.
  - Volumen: **296 kB por ciclo** para los perfiles, frente a ~4,9 MB del resto. El archivo crece menos de un 6 %.
- Un punto por estación: el perfil no depende de la cota pedida. Las variables ausentes se declaran
  (`variables_ausentes`), nunca se rellenan con 0.

## 5. Operación

`nwp-capture.yml`:
- modo `simulacion` (manual): captura y verificación en el runner, sin guardar nada;
- modo `release` (manual): prueba real de extremo a extremo del archivo en Releases;
- modo `real`: cada 2 h (a los :41 de las horas pares), solo con `NWP_CAPTURE=activo` **y** al menos un archivo activo, `GDRIVE_ARCHIVE=activo`
  o `NWP_ARCHIVO=release`.

### 5.1 Archivo en Releases de GitHub (Fase 0, sin credenciales propias)

Decisión del titular (1-dic-2026): arrancar el archivo sin esperar a Drive y fuera del historial git.
- Cada captura se empaqueta en `captura-<UTC>.tar.gz` **determinista** y su `captura-<UTC>.manifest.json`
  (SHA-256 del tar y de cada fichero). `scripts/nwp_archivo_release.py`.
- Se publican como assets de la release mensual `archivo-nwp-AAAA-MM` (prerelease, nunca «latest»), con el
  `GITHUB_TOKEN` del workflow (`contents: write` solo en este job; el checkout no conserva el token).
- **Nunca se reemplaza un asset:** mismo SHA-256 → se omite; otro contenido → conflicto y error.
- Volumen: ~5,4 MB por captura, ~22 MB/día, ~2,6 GB por temporada. No entra en los clones.
- Verificación posterior: descargar tar y manifiesto y ejecutar
  `python scripts/nwp_archivo_release.py verificar --tar … --manifiesto …`.
- Drive sigue siendo el destino previsto; ambos archivos pueden convivir.

### 5.2 Auditoría, huecos y restauración (F0)

- `nwp-archivo-auditoria.yml`, diario a las 07:17 UTC y manual, solo lectura:
  - informa del estado de `NWP_CAPTURE`, `NWP_ARCHIVO`, `GDRIVE_ARCHIVE` y `NWP_ARCHIVO_DESDE` (solo variables, nunca secretos);
  - comprueba cada release `archivo-nwp-*`:
    - pares tar y manifiesto;
    - `digest` SHA-256 de GitHub frente al del manifiesto;
    - verificación completa de las 2 capturas más recientes.
  - detecta **huecos** de más de 9 h y proyecta el volumen mensual.
  - Termina en rojo si hay errores, subidas incompletas o huecos con la captura activa. `scripts/nwp_archivo_auditoria.py`.
- Variable opcional `NWP_ARCHIVO_DESDE` (UTC ISO): inicio de la captura programada. Los huecos anteriores no cuentan.
- **Un hueco no se rellena.** La captura es prospectiva: un pronóstico pasado no se reconstruye. El hueco queda
  registrado y la evaluación lo trata como UNKNOWN.
- **Restauración:** si falla la subida, el paquete queda 7 días como artefacto `paquete-archivo-nwp` del run.
  Se republica con `nwp_archivo_auditoria.py restaurar --dir <artefacto descomprimido>`, con las mismas reglas:
  nunca reemplaza un asset distinto.

### 5.3 Cuota, retención y carácter público (evaluación 2-dic-2026)

- **Límites de GitHub Releases:** hasta 1000 assets por release; cada fichero por debajo de 2 GiB; sin límite al total
  ni al ancho de banda. El archivo usa unos 248 assets al mes (2 por captura × 4 al día), dentro del límite. Un tar
  pesa ~5 MB.
- **Retención:** indefinida. Los assets no caducan, a diferencia de los artefactos de Actions (90 días como máximo).
  No hay borrado automático. Cualquier purga sería una decisión del titular y rompería la reproducibilidad.
- **Carácter público:** el repositorio es público, así que **las releases y sus assets son públicos**.
  - Contienen solo respuestas de Open-Meteo y derivados (Tw), sin secretos ni datos personales.
  - Requisito: atribuir a Open-Meteo en cada release. Está en el cuerpo de las releases nuevas.
  - PENDIENTE: comprobar la licencia vigente de Open-Meteo y las condiciones de redistribución de su API gratuita
    (uso no comercial).
- **Antes de ampliar el archivo** (perfiles verticales, F1): estimar el tamaño por ciclo. Si un tar pasara de
  ~200 MB o la release mensual de 1000 assets, partir por pista o por semana.

### 5.4 Activar la captura programada (decisión del titular)

La captura real no se activa desde el código: la activan dos **variables** del repositorio (no secretos). En GitHub:
*Settings → Secrets and variables → Actions → pestaña Variables → New repository variable*:

**Relanzador encadenado (16-12-2026).** GitHub apenas lanza las tareas programadas de este repositorio: con el cron
cada 2 h, entre las 04:51 y las 18:00 UTC del 16-12 no salió ninguna captura (OBSERVADO en la API de Actions). Por
eso cada captura real termina con el job `relanzar`: espera unos 110 min y lanza la siguiente con `workflow_dispatch`
(permitido con el token del propio flujo). No relanza si ya hay otra captura en cola o en curso, así que la cadena y
el cron no se duplican; el cron queda como respaldo para reiniciar la cadena si se corta. Coste: un runner ocupado
casi todo el tiempo (gratis en un repositorio público). Para pararla: `NWP_CAPTURE` distinto de `activo`, o
cancelar la ejecución en curso.

| Variable | Valor | Efecto |
|---|---|---|
| `NWP_CAPTURE` | `activo` | habilita la captura cada 2 h (a los :41 de las horas pares, UTC). GitHub descarta o retrasa muchas ejecuciones programadas: del 1 al 16-12-2026 solo llegaron unas 1,4 de las 4 diarias previstas. Una misma pasada capturada dos veces se archiva dos veces y NWP-EVO conserva la primera. **Sola no basta:** hace falta además un archivo activo |
| `NWP_ARCHIVO` | `release` | archivo en la release mensual (§5.1). Con `NWP_CAPTURE=activo`, habilita también NWP-EVO (`nwp-evolucion.yml`), que se lanza tras cada captura correcta y, como respaldo, a diario a las 08:23 UTC |
| `GDRIVE_ARCHIVE` (alternativa) | `activo` | archivo en Drive (`docs/DATA-PERSIST.md` §7; necesita sus secretos). NWP-EVO no lee de Drive |
| `NWP_ARCHIVO_DESDE` (opcional) | fecha UTC ISO de activación, p. ej. `2026-12-15T22:41:00Z` | la auditoría no cuenta como huecos los días anteriores |

Mínimo recomendado: `NWP_CAPTURE=activo` y `NWP_ARCHIVO=release`.

Antes de la primera pasada programada conviene lanzar a mano `nwp-capture.yml` en modo `release` y comprobar que
la auditoría queda en verde. Al estar el repositorio público, **los assets archivados son públicos** (§5.3).
Para pararlo, basta con borrar o cambiar `NWP_CAPTURE`.

En local:
```bash
python scripts/nwp_capture.py capture --out /ruta/privada --dias 10
python scripts/nwp_capture.py verify  --root /ruta/privada
python scripts/nwp_capture.py upload  --root /ruta/privada --backend gdrive
```

## 6. Límites

- Open-Meteo interpola a la cota pedida con un gradiente fijo y no representa inversiones. El original lo guarda
  tal cual y no lo corrige.
- No es una verificación: emparejar capturas con observaciones es trabajo del ledger y de una evaluación
  posterior, con protocolo congelado y verificación independiente.
