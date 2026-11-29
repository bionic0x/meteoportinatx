# DATA-PERSIST · Archivo persistente de los datos publicados y del estado nival

**Fecha:** 29-11-2026. **Estado:** diseño más implementación **inerte**. Nada se archiva hasta que el titular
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
| B. Rama huérfana en este repositorio público | Gratis | Alta | **Descartada** en `FORECAST-LEDGER-P0.md`: publica mediciones y abre dudas de licencia (PORTUS) | No |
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
