# DATA-PERSIST · Archivo persistente de los datos publicados y del estado nival

**Fecha:** 29-11-2026, ampliado el 30-11-2026 (verificación y restauración). **Estado:** diseño más implementación **inerte**. Nada se archiva hasta que el titular
configure el destino (§4). No activa proveedores de pago ni guarda credenciales en el repositorio.

## 1. Por qué

Hoy no se conserva nada entre ciclos:
- **Pages** solo sirve el último ciclo.
- El backend de **Render Free** pierde su disco al dormirse (`BACKEND-PERSISTENTE.md`).
- El **ledger forense** necesita una máquina Linux con disco propio que todavía no existe
  (`FORECAST-LEDGER-P0.md`, §5.5).

Sin archivo:
- **GEO-07** no puede validar R1, los diagnósticos actuales del motor, más que de forma prospectiva (protocolo §7).
- **SEPI-OPS** no puede medir si el CSV nivológico revisa sus valores, y M0c-O sigue en UNKNOWN
  (`SEPI-OPS-AUDITORIA.md`).
- **La interfaz** no puede reproducir episodios pasados.

## 2. Qué se archiva

| Contenido | Frecuencia | Tamaño medido (gzip) | Para qué |
|---|---|---|---|
| Partes públicas de Portinatx: core, radar (6 fotogramas con dBZ cuantificado), series, atmos, sat, mar, modx y forense | Cada 6 h | ≈ 120 kB por ciclo; el radar crece con los ecos | R1, reproducción de episodios, forense |
| Partes públicas del Pirineo: core, grid, series y extended (el DEM es estático) | Cada 6 h | ≈ 78 kB por ciclo | R1 de GEO-07 (föhn, orografía, cota), reproducción |
| Extracto del «Modèle de Simulation Nivologique»: macizos 69–74, llano, todas las altitudes, año en curso hasta la fecha | Una vez al día | ≈ 80 kB | Revisiones del SWE₀ (SEPI-OPS) y M0c-O prospectivo |
| `manifest.json`: SHA-256 de cada fichero, emisión de cada dominio, ficheros ausentes y hash del manifiesto anterior | Cada ciclo | < 2 kB | Integridad, detección de huecos |

**Volumen:** unos 1,1 MB al día y **unos 400 MB al año**. Lo medido el 29-11-2026: 13 ficheros y 344 kB en un
ciclo con el extracto nival.

**No se archivan:**
- **Credenciales y estados privados:** ni `state.json`, ni `config.env`, ni la evidencia del propietario.
- **Datos ya archivados por su proveedor y descargables después:** observaciones de Météo-France y de la XEMA, y
  reanálisis.
- **Teselas de radar originales.** Lo que sí se archiva es la parte `radar` de Portinatx: 6 fotogramas de 10 min
  por ciclo, en una rejilla de unos 2,5 km (0,025°) con dBZ cuantificado. Como se captura cada 6 h, quedan **unos
  60 min de radar por cada 6 h**, no una serie continua. El archivo continuo de reflectividad es otro problema
  (GEO-07, inventario D4–D6).

## 3. Opciones

| Opción | Coste | Durabilidad | Encaje | Veredicto |
|---|---|---|---|---|
| **A. Repositorio privado de GitHub** + workflow programado | Gratis | Alta, pero Git no es WORM: hay que proteger la rama | Ya elegido en `FORECAST-LEDGER-P0.md` §5.5. Unos 400 MB al año caben varios años (GitHub recomienda repositorios < 5 GB) | **Recomendada** |
| B. Rama en este repositorio público | Gratis | Alta | Descartada en `FORECAST-LEDGER-P0.md` por publicar mediciones y por licencia (PORTUS); **el titular la reabrió el 2026-12-15** para los `.jsonl` de `ledger/`, `archivo/` y `archive/` (rama `datos/ledger-carreteras`). La licencia sigue sin resolver | Aceptada por el titular, sin sustituir a A |
| C. Artefactos de GitHub Actions | Gratis | **90 días como máximo** | Solo sirve de búfer | No como archivo |
| D. Almacenamiento de objetos (R2, B2, S3) | Capa gratuita, pero con alta en un proveedor que puede pedir medio de pago | Alta | Requiere **consentimiento expreso** (proveedor externo o de pago) | Alternativa si A se queda corto |
| E. Zenodo (DOI) con congelaciones por temporada | Gratis | Muy alta, inmutable | Para publicar conjuntos cerrados, no para ingesta cada 6 h | Complemento de A, al cerrar cada temporada |
| F. Equipo Linux propio (systemd, ya hay plantillas) | Hardware propio | Depende del disco y de las copias | Necesario para el ledger P0 con PORTUS | Complemento, no sustituto |

**Recomendación:**
- **A** desde ya.
- **E** al final de cada temporada, por ejemplo el 30 de junio, como copia inmutable y citable.
- Cuando el repositorio supere unos 2 GB, rotar las temporadas cerradas a archivos comprimidos en Releases del
  propio repositorio privado (cada fichero admite hasta 2 GB).

## 4. Activación (solo la puede hacer el titular)

1. Crear un **repositorio privado**, por ejemplo `bionic0x/meteoportinatx-archivo`, con una rama por defecto y una
   **protección de rama** que impida force-push y borrado.
2. Crear un **PAT de grano fino** con acceso solo a ese repositorio y permiso Contents: read & write. Fija su
   caducidad y añádela a la vigilancia de `credential-expiry.yml` si quieres que avise.
3. En este repositorio, en Settings → Secrets and variables → Actions:
   - secreto `ARCHIVE_TOKEN` = el PAT;
   - **variable** `ARCHIVE_REPO` = `bionic0x/meteoportinatx-archivo`.
4. Lanzar **«Archive published data…» a mano una vez** (workflow_dispatch) y revisar en el repositorio privado la
   carpeta `snapshots/AAAA/MM/DD/HHMMZ/` y su `manifest.json`.

5. **Comprobar la integridad y la restauración** (lista de aceptación de la activación):
   - lanzar a mano **«Verify the private archive…»** (`archive-verify.yml`). Debe terminar en verde con
     `integro: true`, la cadena de manifiestos enlazada y la restauración de la última instantánea con todos sus
     JSON legibles;
   - comprobar que los ficheros `AUSENTE`, si los hay, coinciden con las caídas reales de la publicación;
   - repetir el paso 4 a las 6 h y confirmar que la segunda instantánea enlaza con la primera.

   La activación solo se da por buena con esas tres comprobaciones en verde. Hasta entonces, SEPI-OPS y el ledger
   del Pirineo no deben contar con el archivo.

Mientras no exista `ARCHIVE_REPO`, el job se salta: no falla ni consume minutos más allá de la evaluación de la
condición. Si existe `ARCHIVE_REPO` pero falta el token, **falla de forma cerrada**, con error visible y sin
archivar.

## 5. Diseño

- `scripts/archive_snapshot.py` (Python estándar, con pruebas en `tests/test_archive_snapshot.py`):
  - descarga las partes **publicadas** (lo mismo que ve el usuario, no los estados privados);
  - las comprime con gzip determinista y escribe `snapshots/AAAA/MM/DD/HHMMZ/` con su manifiesto;
  - **nunca sobrescribe** una instantánea existente;
  - una parte que falla se registra como `AUSENTE`, nunca como cero ni con la copia anterior.
- **Encadenamiento:** cada manifiesto incluye el SHA-256 del anterior. Detecta corrupciones y huecos, **no
  manipulación**: quien controla el repositorio puede recalcular la cadena.
- `scripts/archive_verify.py` (pruebas en `tests/test_archive_verify.py`):
  - `verify` comprueba el SHA-256 y el tamaño de cada fichero, que no haya ficheros sin declarar ni «ausentes»
    que reaparezcan, la cadena de manifiestos y los **huecos** de más de 6 h + 45 min (tolerancia propuesta, no
    calibrada). Un hueco o una ausencia declarada se informan aparte: **no son errores de integridad**, porque
    nunca se rellenan;
  - `restore` restaura una instantánea solo si supera la verificación y enlaza con la anterior. Descomprime sin
    sobrescribir nada y copia el manifiesto.
- `.github/workflows/archive.yml` verifica la instantánea nueva y su enlace con las anteriores **antes de
  empujar**: si algo no cuadra, no se empuja.
- `.github/workflows/archive-verify.yml` (semanal y manual, solo lectura) hace la verificación completa y un
  simulacro de restauración de la última instantánea.

**Restauración manual:**

```bash
git clone <repositorio privado> archivo     # con tus credenciales, nunca en este repositorio
python scripts/archive_verify.py verify  --root archivo/snapshots
python scripts/archive_verify.py restore --root archivo/snapshots --snapshot 2026/12/01/0653Z --dest /ruta/vacía
```

- `.github/workflows/archive.yml`:
  - se ejecuta a los :53 de cada 6 h, unos 30 min después de la publicación;
  - el token solo viaja en una cabecera efímera enmascarada y no se escribe en disco;
  - `permissions: contents: read` en el repositorio público.

## 6. Límites

- Archiva lo **publicado**, que ya es una proyección filtrada del motor. Si una variable no se publica, no se
  archiva: por ejemplo, perfiles completos de modelo o campos 2D a resolución nativa.
- Cada 6 h, no cada ciclo del backend.
- La captura depende de que Pages esté al día. Si el ciclo está caducado, se archiva igualmente y la edad queda
  registrada en `emision`. Un dato viejo sigue siendo visible como tal.
- Sin verificación independiente; está prevista a partir del 2-12.

## 6. DATA-PERSIST v2: almacenamiento desacoplado y Google Drive (30-11-2026)

**Estado:** implementado y **sin activar**. No hay ninguna transferencia en marcha ni ningún workflow nuevo.

**Arquitectura:**
- La captura (`archive_snapshot.py`) y la verificación (`archive_verify.py`) no cambian.
- `scripts/archive_store.py` **transporta** instantáneas ya verificadas a un backend con un contrato común:
  `stat`, `put` (nunca sobrescribe), `get` y `quota`.
- SEPI, GEO y NWP leen instantáneas restauradas en local, así que **no dependen del proveedor**.

| Backend | Función | Estado |
|---|---|---|
| Local (`--backend local --dest …`) | Desarrollo y análisis | Listo |
| **Google Drive** (`--backend gdrive`) | Archivo principal propuesto | Listo, **inactivo** sin credenciales |
| Repositorio privado | Manifiestos y registros ligeros (`archive.yml` actual) | Sin cambios; sigue inerte |
| iCloud Drive o S3 compatible | Copia secundaria o alternativa futura | Sin implementar (el contrato permite añadirlos) |

**Garantías de Google Drive** (pruebas en `tests/test_archive_store.py` con un Drive simulado):
- **OAuth con alcance mínimo `drive.file`:** la aplicación solo ve los ficheros que crea, no el resto de la unidad.
- **Credenciales solo en el entorno:** `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN` y
  `GDRIVE_FOLDER_ID`. Sin ellas, no hay ninguna petición. Ni el token ni las respuestas de error se imprimen.
- **Compresión y SHA-256** heredados del manifiesto. Tras cada subida, Drive devuelve `sha256Checksum` y `size`;
  si no coinciden, la subida falla.
- **Nunca sobrescribe:** el mismo contenido se omite y un contenido distinto es un conflicto que detiene la
  subida. El manifiesto va **el último**, así que una instantánea sin manifiesto está incompleta.
- **Reanudación:** la subida va en trozos de 8 MiB y la sesión se guarda en `~/.cache/meteoportinatx/`. Tras un
  corte, la siguiente ejecución continúa desde el último byte confirmado. Los errores 429 y 5xx se reintentan
  con espera exponencial.
- **Cuota:** se consulta antes de subir y se exige un margen (1 GB por defecto). Sin espacio, no se sube nada.
- **Restauración:** `restore` descarga, comprueba cada SHA-256 y deja la instantánea en el formato que verifica
  `archive_verify.py`. La prueba restaura desde el Drive simulado y verifica.
- **Retención por tipo de dato:** `retention_plan` solo produce un **plan**; no hay ningún borrado implementado.
  Por defecto se conserva todo, y radar y malla tienen una propuesta de 400 días que decide el titular.

**Para activarlo** (solo el titular, cuando decida):
1. En Google Cloud Console, crear un proyecto y un cliente OAuth («aplicación de escritorio»), con la pantalla
   de consentimiento en **producción**. En modo prueba, los tokens de actualización caducan a los 7 días.
2. Obtener un token de actualización con el alcance `https://www.googleapis.com/auth/drive.file` usando tu propio
   cliente (por ejemplo, OAuth 2.0 Playground con «Use your own OAuth credentials»).
3. En tu máquina, con las tres variables: `python scripts/archive_store.py gdrive-init`, que imprime el
   `GDRIVE_FOLDER_ID`.
4. Probar a mano: `push` de una instantánea, `quota` y `restore` a una carpeta vacía, y después
   `archive_verify.py verify` sobre lo restaurado.
5. Solo entonces se propondrá un workflow que haga `push` tras cada captura y una restauración semanal desde
   Drive, con las cuatro variables como secretos de GitHub.

Google Drive es el archivo científico, **no** un CDN de teselas ni el servidor de la web.

## 7. CLOUD-03: operación del archivo en Google Drive (30-11-2026)

**Estado:** implementado en **modo simulación**. No hay ninguna transferencia real hasta que el titular supere la
prueba real y active el archivo de forma explícita.

**Workflows:**

| Workflow | Cuándo | Qué hace |
|---|---|---|
| `archive-gdrive.yml`, modo `simulacion` | Manual (por defecto) | Captura, verifica y simula la subida. Sin credenciales ni red hacia Drive. No guarda nada |
| `archive-gdrive.yml`, modo `prueba` | Manual | **Prueba real** de subida y restauración de un objeto pequeño en `pruebas/` y lectura de la cuota |
| `archive-gdrive.yml`, modo `real` | Cada 6 h (`58 */6`) **solo** con `GDRIVE_ARCHIVE=activo` | Trae de Drive el manifiesto de la última instantánea completa (ancla de la cadena), captura, verifica la cadena y sube: datos primero, manifiesto el último. Margen de cuota de 1 GB |
| `archive-gdrive-verify.yml` | Semanal (lunes, 04:37 UTC) **solo** con `GDRIVE_ARCHIVE=activo` | Restaura la última instantánea desde Drive, comprueba cada SHA-256, descomprime, lee cada JSON y exige 2 GB libres. Una cuota desconocida cuenta como fallo, no como espacio suficiente |

**Alertas:** si falla una ejecución real o la verificación semanal, se abre una incidencia en GitHub o se comenta
en la que ya esté abierta, con el enlace a la ejecución. La incidencia no contiene datos ni secretos.

**Cadena en un disco vacío:** el runner no conserva el archivo. `latest` localiza la última instantánea **con
manifiesto**, porque una sin manifiesto es una subida cortada y se ignora. Después, `pull-manifest` trae solo ese
manifiesto. La nueva captura enlaza con su SHA-256 y `archive_verify.py verify --ultimas 1` comprueba el enlace
antes de subir nada.

**Procedimiento único (recomendado, 1-12-2026):** en tu máquina, con `gh` autenticado:

```bash
python scripts/drive_setup.py activar --cliente ~/Descargas/client_secret_XXXX.json   # prueba, sin activar nada
python scripts/drive_setup.py activar --cliente … --activar-archivo                 # activa solo si la prueba pasa
python scripts/drive_setup.py comprobar                                             # Drive, secretos, variables y últimas ejecuciones
python scripts/drive_setup.py restaurar --snapshot ultima --destino /ruta/vacía     # restaura, verifica y descomprime
```

`activar` encadena los 8 pasos y se para en el primer fallo:
1. lee el JSON del cliente;
2. abre el navegador para la autorización (PKCE);
3. crea la carpeta;
4. hace una prueba real local de subida y restauración;
5. guarda las credenciales en `~/.config/meteoportinatx/gdrive.env` con permisos 600;
6. guarda los secretos con `gh secret set`, siempre por la entrada estándar;
7. lanza la prueba real en GitHub y espera el resultado;
8. activa `GDRIVE_ARCHIVE` **solo** con `--activar-archivo` y si la prueba de GitHub ha pasado. `--activar-captura`
   activa además `NWP_CAPTURE`.

Lo único manual es crear en Google Cloud el cliente «Aplicación de escritorio», con la Drive API habilitada y la
pantalla de consentimiento en producción, y descargar su JSON.

**Inicialización paso a paso** (alternativa manual, en tu máquina; ningún paso pasa por el chat ni por el repositorio):
1. En Google Cloud Console, crear un proyecto, activar la Drive API y crear un cliente OAuth de tipo
   **«Aplicación de escritorio»**. Publicar la pantalla de consentimiento en **producción**, porque en modo prueba
   el token caduca a los 7 días.
2. `export GDRIVE_CLIENT_ID=… GDRIVE_CLIENT_SECRET=…` y después `python scripts/archive_store.py gdrive-auth`.
   Se abre el navegador, autorizas el alcance `drive.file` y el script recibe el código en `127.0.0.1` con PKCE.
   Imprime el token de actualización **solo en tu terminal**. Rechaza el token si no trae ese alcance o si no hay
   token de actualización.
3. `export GDRIVE_REFRESH_TOKEN=…` y `python scripts/archive_store.py gdrive-init`, que imprime el
   `GDRIVE_FOLDER_ID`.
4. Guardar los cuatro valores como secretos del repositorio:
   `gh secret set GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN` y `GDRIVE_FOLDER_ID`.
5. Lanzar `archive-gdrive.yml` en modo **`prueba`**. Debe terminar con `"restaurado_identico": true` y una cuota
   legible.
6. Solo entonces: `gh variable set GDRIVE_ARCHIVE --body activo`. A partir de ese momento corren el archivo
   cada 6 h y la restauración semanal.

**Desactivar:** `gh variable delete GDRIVE_ARCHIVE`. Revocar el acceso desde la cuenta de Google desactiva también
el token.

**Lo que no hace:** no borra nada en Drive, porque la retención sigue siendo solo un plan. Tampoco sustituye al
repositorio privado de `archive.yml`, que sigue inerte, ni publica nada en la web.
