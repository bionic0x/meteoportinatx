# Hoja de ruta de MeteoPortinatx (estado a 26-12-2026)

Lo que sigue hasta «Histórico» es lo vigente. Clases de resultado, siempre separadas: observado, retrospectivo,
prospectivo y experimental. Nada de esta hoja cambia pesos operativos ni avisos.

## Dónde estamos

- **Publicado:** v0.7.3 (21-12-2026), en `main`. La web se actualiza sola; Render se redespliega a mano.
- **En desarrollo:** `release/0.8.0-dev`, línea experimental de observación por satélite, mar y modelos de nieve.
  Decisión del titular (23-12-2026): alcance completo. **Su puerta de aceptación sigue en «no apta»:** 37 de 95
  criterios superados, 41 parciales y 17 bloqueados (el 24-12 eran 33, 36 y 26).
- **Datos prospectivos:** la captura de pronósticos funciona a diario y se archiva en Releases y en Drive. Las
  comparaciones A1 con Météo-France cubren pocos días y estaciones: **no permiten afirmar acierto todavía**.

## Camino a la 0.8.0

| Línea | Qué falta | Depende de |
|---|---|---|
| Temperatura del mar (CMEMS) | Licencia, resolución efectiva, qué celdas se observaron e incertidumbre local | Titular: licencia |
| Catálogo STAC | Comparar huellas entre catálogos y resolver los criterios «no aplicable» | Titular: regla de la puerta |
| Nieve FSC, SCL y NDSI | Medidas independientes, errores por banda y licencias | Titular y terceros |
| Temperatura del suelo | Piloto cerrado como **parcial**: sin confirmar en el Pirineo desde 1500 m. Falta decidir si se sigue con otro producto (VNP21 terminó el 2-11-2026) | Titular |
| Albedo | El producto de la NASA no sirve aquí con la calidad exigida. Elegir otra fuente, por ejemplo Sentinel-2, o aceptar menos calidad; después, hora, soporte y error | Titular |
| Radar SAR | Filiación de 16 productos | Respuesta de Copernicus |
| Modelos de nieve H10/H11 | Episodios prospectivos reservados e independientes | Tiempo |

### Bloqueos del informe del 24-12: cómo están

| Bloqueo | Estado | Detalle |
|---|---|---|
| Copia permanente de los 208 artefactos | **Resuelto** | Los 208 están en Drive y se releyeron el 26-12 (ejecución 51931821525) |
| Archivos NIVO que solo estaban en `main` | **Resuelto** | PR 881. El resto de `main` y `release` sigue separado: 326 archivos solo en `main` |
| macOS en el piloto de la NASA (PR 879) | **Resuelto** | Fusionado |
| Capa única de 61,5 cm en H11 | **Resuelto** | [Remallado](NIVO-H11-REMALLADO.md). Todavía sobra espesor |
| 30 episodios de fusión de H11 | **Ejecutado; sin validar** | [Fusión](NIVO-H11-FUSION.md): las 30 terminan solo tras una corrección posterior. La [escorrentía](NIVO-H11-ESCORRENTIA.md) sí superó su prueba en 74 ventanas nuevas |
| SnowPappus sin compilar | **Resuelto; sin validar** | Conserva la nieve en [relieve real](NIVO-SNOWPAPPUS-RELIEVE.md); faltan medidas de nieve en el terreno |
| XEMA de varios años | **Parcial** | 108 de 108 meses capturados, tres estaciones; con [control propio](NIVO-XEMA-MENSUAL.md) de lecturas sin validar |
| Temperatura y albedo de la NASA | **Parcial** | [Piloto](GEO-OBS-SUPERFICIE.md) ejecutado; límites en la tabla anterior |
| Albedo espectral de Col de Porte | **Parcial** | [486 de 846 espectros](NIVO-ALBEDO-COL-DE-PORTE.md) sin señales de error; no reproduce la selección de los autores |
| ALICE-20 (PR 864) | **Pendiente** | CI en verde. Faltan documentos que hay que pedir por registro |
| Originales de AERIS y ERHIN | **Pendiente** | Exigen formulario del titular |
| Validación independiente de H10/H11 | **Pendiente** | [Crocus y H11](NIVO-CROCUS-H11.md) se han medido con un lisímetro, pero en una sola estación ya usada |

Detalle: [aceptación](ACEPTACION-0.8.0-ALPHA.md), [licencias](GEO-OBS-LICENCIAS-0.8.0.md),
[recibos conservados](datos/geo-obs/recibos-congelados/README.md).

## Fechas que no esperan

- **2-1-2027:** caducan ocho artefactos que leen los workflows `regional-grid-*`. Hay copia en Drive; falta migrar la lectura.
- **10-1-2027:** termina el piloto RC4. Falta decidir dónde se archiva su resultado.
- **16-1-2027:** caducan 32 artefactos más de ALP, A1 y GEO-05. También tienen copia en Drive.
- **Desde el 17-1-2027:** caducan los artefactos que leen las demás auditorías de la 0.8.0. Hace falta una conservación general.

## Decisiones del titular

1. Render: nada pendiente ahora. Incluye el PR 862 y la paridad está en verde el 26-12. Habrá que redesplegarlo
   cuando la versión `0.8.0-dev` llegue a `main`.
2. Enviar a Copernicus la consulta sobre los productos de radar.
3. Almacén duradero (issue 257): **decidido el 25-12, Drive como archivo oficial**. Falta revisar el diseño (PR 903 y 905).
4. Licencias: aportar los textos oficiales que rechazan la lectura automática y aceptar la revisión.
5. Decidir si se sigue con la temperatura del suelo y con qué fuente de albedo.
6. PR 864 (ALICE): fusionarlo o esperar a los documentos.
7. Enviar los formularios de AERIS y ERHIN, y la solicitud de los documentos que faltan de ALICE-20.

## Siguiente trabajo sin decisión pendiente

- Copia de pronósticos en Drive: el índice puede no coincidir con el archivo si se repite una captura.
- Aviso automático si falla el archivo A1 de Météo-France.
- Conjunto acumulado de comparaciones, hoy limitado a ventanas de 7 días.

---

# Histórico: estado del 30-11 al 7-12-2026

**No está vigente.** Se conserva como registro. Desde entonces se activó la captura prospectiva, el archivado en
Drive es real y se publicaron las versiones v0.7.0 a v0.7.3. El «laboratorio v0.7» que se menciona abajo es un
prototipo de diseño, no esas versiones.

> **Actualización 7-12-2026.** Desde el 1-12 se fusionaron también #130–#138: archivo de pronósticos en Releases (#130) y su auditoría F0 (#131), perfiles verticales (#133), verificación SEPI (#134), previsión experimental a 10 días (#135) y las correcciones del triaje (#136, #138). Evaluación, estado de las 12 issues abiertas y próximos pasos en [Estado del proyecto](ESTADO-PROYECTO-2026-12-07.md); la secuencia de la §2 queda sustituida por la de ese documento.

**Este documento sustituye** a los estados y resúmenes anteriores del 30-11, que daban como pendientes los PR
#100–#103, #107 y #111. Todos están fusionados: `main` estaba en `c4db20f` y la regresión estaba en verde.

Clases de resultado (protocolo §6.10): observado, retrospectivo, prospectivo y experimental, siempre separados.
Nada de esta hoja de ruta cambia los pesos operacionales ni publica la v0.7.

## 0. Fase C · hacia la v0.7 «Atmospheric Spatial Intelligence» (mandato del 30-11-2026, 16:14)

La Fase B queda **cerrada técnicamente**: implementación integrada y verificada por CI, todavía no operativa ni
validada científicamente. Referencia: `main` en `ba9783d`.

| Bloque | Trabajo | PR | Estado | Bloqueo externo |
|---|---|---|---|---|
| Infra P0 | Procedimiento único de Drive (`drive_setup.py`) y caducidad leída del token | #118 | Fusionado | **OAuth del titular** |
| Infra P0 | «Credential expiry» | #118 | Diagnosticado: los fallos son del 11-11 y estaban resueltos; el aviso de Météo-France se resuelve leyendo `exp` | — |
| Modelos P0 | Ciclos contra proveedores (DWD, ECMWF, NOAA y CMC) | #119 | Fusionado; dos veces al día | — |
| Modelos P0 | GRIB original de DWD para ICON-EU-EPS (Td desde qv y ps) | #119 | Prueba real hecha; **Td sin validar** | — |
| Modelos P0 | AIGEFS y AROME: variables ausentes | #119 | Fuentes alternativas identificadas, sin implementar | — |
| Modelos P0 | Campos 2D y perfiles 3D (ASI-01) | #120, #121 | Fusionado; datos reales generados en Actions | Cuota de Open-Meteo |
| Producto P0 | Laboratorio v0.7: relieve, frentes, corte, 3D y Snowmaking Intelligence | #121 | Fusionado, **sin publicar** | QA y decisión del titular |
| Investigación P1 | GEO-01b, GEO-03, GEO-05, inventario de innivación y accesos | #122 | Borradores **sin congelar** | Cooperación de las estaciones y clave CDS |
| Verificación | Paquetes de evidencias de 11 equipos (Fase B y C) | #122 | Preparados, sin ejecutar | **Host y cuota de agentes** |



| Id | Trabajo | Prioridad | PR | Estado | Bloqueo externo |
|---|---|---|---|---|---|
| B1 | CLOUD-03: archivado en Google Drive | P0 | #112 | Implementado en simulación | **OAuth del titular** y prueba real |
| B2 | NWP-05: captura prospectiva | P0 | #113 | Implementado; la captura programada sale `skipped` (0 datos acumulados) | **Activación del titular**: la vía Releases (#130, #131) ya no depende de Drive (B1) |
| B3 | NWP-06: metadatos y calidad | P0 | #114 | Implementado en la sombra | Ninguno |
| B3b | NWP-EVO: evolución entre pasadas (multinivel, vectorial, martingala) | P1 | — | Implementado con capturas sintéticas; sin datos reales | Depende de B2 (captura activa) |
| B4 | OBS-03: Davis y QC B0–B3 | P0 | #115 | Conectores inertes, QC implementado, atribución verificada | **Cooperación de CYNP y MeteoCadí** |
| B5 | Ampliación territorial | P1 | #116 | Arquitectura preparada; solo el oriental se publica | Metadatos de las estaciones P1 |
| B6 | Ante/NEXUS | P0 | #117 | Equipos y criterios registrados | **Cuota de agentes (2-12) y host** |
| B6 | Revamp v0.7 | P0 | #117 | Prototipo de laboratorio con 4 vistas | Desarrollo y QA; decisión del titular |
| — | ERA5, CERRA y SEAS5 | P1 | — | Sin empezar | **Clave CDS** y licencias |

## 2. Secuencia propuesta

Actualizada el 7-12-2026 (#112–#117 ya están fusionados desde el 30-11).

1. **Titular:** activar la captura prospectiva por la vía Releases (`NWP_CAPTURE=activo`, `NWP_ARCHIVO=release`). No requiere Drive. Hecho cuando haya 7 días seguidos con al menos 2 capturas programadas al día.
2. **Titular (opcional):** OAuth de Drive (`docs/DATA-PERSIST.md` §7) para el archivado en Drive, que deja de bloquear la captura.
3. **Titular:** redesplegar Render (va por detrás de `main`: sin relieve fino ni cubeta fría) y pasar la paridad a comprobar el commit.
4. **Titular:** enviar las solicitudes de `docs/OBS-SOLICITUDES.md`. Cuando lleguen permisos y metadatos:
   - permisos en `permisos/`;
   - conectores Davis;
   - primera evaluación QC de temporada.
5. **Desde el 2-12:** ejecutar los equipos de `docs/ante/EJECUCION-FASE-B.md` como puerta de aceptación.
6. v0.7: iteración de diseño en el laboratorio. Los campos en rejilla (3D, frentes) dependen de una nueva fuente
   de datos que hay que decidir.
7. Pruebas propuestas, sin hacer:
   - tubería GRIB de DWD para la humedad de ICON-EU-EPS (NWP-06 §4);
   - corrección de los P2 de atribución en la web (`OBS-SOLICITUDES.md` §1).

## 3. Lo que no se hará sin una decisión expresa

- Cambiar los pesos operacionales o activar el aprendizaje adaptativo.
- Congelar protocolos científicos, seleccionar episodios definitivos o declarar habilidad predictiva sin
  verificación independiente.
- Publicar la v0.7 o activar un dominio occidental.
- Activar proveedores de pago o usar redes privadas sin permiso y sin atribución.
