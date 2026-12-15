# Hoja de ruta de MeteoPortinatx (estado a 7-12-2026)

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
