# Estado del proyecto — 7 de diciembre de 2026

> **Corrección (7-12, 13:00Z):** la primera versión decía que Render no servía datos. Era un arranque en frío del plan gratuito; ver E-03.

Evaluación hecha con el toolkit Ante/NEXUS: tres equipos en paralelo (triaje de issues de ciencia y motor, triaje de operaciones y producto, salud del proyecto) y un verificador independiente para los arreglos. Base: `main` en `84da655` (PR #135). Las afirmaciones van marcadas como observadas salvo que se indique otra cosa.

## Veredicto: seguir, con condiciones

El código está sano: 730 pruebas en verde con navegador real, ninguna saltada; `ruff`, integridad y compilación limpios; CI en unos 2 minutos. El problema no es la calidad sino el **rumbo**: en 25 días se fusionaron más de 100 PRs y casi todo lo nuevo está preparado pero sin activar, mientras el objetivo de «aprender» (pronóstico congelado frente a observación) no ha empezado a acumular datos.

## Hallazgos principales

| ID | Gravedad | Hallazgo |
|---|---|---|
| E-01 | Alta | **El archivo prospectivo no crece.** La captura NWP programada sale `skipped` siempre (faltan `NWP_CAPTURE`/`NWP_ARCHIVO`); el archivado también. Solo hay 2 capturas manuales en la release `archivo-nwp-2026-12`. Ningún workflow fija `METEO_LEDGER`. Los días perdidos no se recuperan. |
| E-02 | Media | **El estado declarado no coincide con lo publicado.** `RELEASE_STATUS.json` sigue en 0.6.0 del 11-11 y dice que AEMET no tiene clave (en producción está `ok`); `RELEASE-NOTES` tiene secciones «sin publicar» ya publicadas; el README promete publicar cada 6 h y lo medido es unas 2 veces al día, con fallos de despliegue en Pages y un hueco máximo de 39,5 h. |
| E-03 | Media | **Render va por detrás de `main`.** Tras un arranque en frío devuelve `503` durante uno o dos minutos y después sirve los dos dominios (comprobado a las 12:44Z; una primera medición a las 12:39Z, en pleno arranque, se leyó por error como caída). Ejecuta código anterior al 25-11: su Pirineo no trae relieve fino ni cubeta fría. La comprobación diaria de paridad compara solo la versión, así que no lo detecta. |
| E-04 | Media | **Elementos inertes acumulados:** unos 13 módulos en sombra, simulación o «sin activar», de 6 a 26 días de antigüedad, sin fecha de activación ni de retirada. |
| E-05 | Baja | **Peso del repositorio:** `docs/` pasó de unas 2.400 a 260.000 líneas (48 MB; las capturas de `docs/ux-review/` ocupan 35 MB) y `lab/` 17 MB. |
| E-06 | Baja | 46 acciones de workflows fijadas por etiqueta, ninguna por SHA (los permisos sí son mínimos). Un dato de contacto personal figura en el `User-Agent` de `src/pirineo.py`; conviene sustituirlo por un contacto genérico del proyecto. |

## Arreglado en este ciclo (PR #136)

- El canal de lluvia leía como actual el METAR de las 23:30Z del día anterior (orden por texto «HHMMZ»): ahora se ordena por instante real, con test de regresión.
- La guarda de privacidad de `deploy.yml` comprobaba un campo inexistente (`root`) y nunca podía saltar: ahora comprueba `source_root`/`label`.
- Decidir (Casa, Barca y la tarjeta oficial del perfil Meteo) mostraba `watch`, `quiet` y `UNKNOWN` en la vista en español.
- #8: la consola decía «vecindad ±17 km»; el radio real es 30,2 km.
- #22: «Radar HF · media» se mostraba como actual aunque el motor lo marcara antiguo.
- #9: la documentación decía que CNP no se consulta; está activo desde #104.

## Issues abiertas

| Issue | Estado | Lo que falta | ¿Decide el dueño? |
|---|---|---|---|
| #20 Alarma con una sola fuente | Resuelta en código (PR #29) | Aceptar el criterio «ninguna observación aislada llega a alarma» | Sí, aceptar |
| #7 Archivo congelado | Parcial | Datos reales (E-01), baseline oficial, CRPS y bloques por episodio | Sí: activar captura y almacén |
| #8 Vecindad y pareo marino | Parcial | Publicar el resultado del pareo boya/modelo y documentar un caso real | No |
| #10 Advección y ETA | Parcial | Benchmark 10/30/60/120 min frente a persistencia; necesita archivo de radar | Sí: activar archivo |
| #21 Umbral dBZ y Z–R | Parcial | Comparativa radar–pluviómetro: `bias.n = 0` porque los pares no persisten | Sí: dónde persistir |
| #22 Edad real de HF y PORTUS | Parcial | Calibrar límites con la cadencia real archivada | Solo para calibrar |
| #9 ClimayNievePirineos | Parcial | Metadatos de las 4 estaciones, política de retención, corroboración | Sí, si el permiso basta |
| #11 Diez segundos | Parcial | 20 sesiones con usuarios reales (hay 0) | Sí: reclutamiento |
| #18 Paridad y fuente oficial | Parcial, casi resuelta | Paridad por commit, no por versión; clave AEMET caduca el 2027-02-02 | Sí: redesplegar |
| #23 Render Free | Parcial | Redesplegar (va por detrás de `main`) y monitor de disponibilidad que tolere el arranque en frío (unir con #18) | Sí: Render |
| #32 Rejilla y navegador | Parcial (2 de 6) | Rejilla real (hoy Open-Meteo responde 429), fixture real, DST, rendimiento móvil | Sí, si hace falta cuota |
| #77 Épica vNext | Abierta (G0 con revisión independiente NEEDS WORK, ver `docs/ux-review/UI-00/REVISION-INDEPENDIENTE.md`; aceptación de G0 pendiente del dueño) | G1–G5; propuesta: cerrar y abrir una issue por puerta | Sí: G1 |

Defecto sin issue que requiere criterio científico: el canal radar marca «seguimiento» por un eco a ≤60 km aunque no haya ecos a ≤30 km (`src/portinatx_degen.py`, canal radar). El código lo presenta como diseño; cambiarlo es decisión del dueño.

## Próximos pasos, por valor

| # | Acción | Esfuerzo | Decide | Hecho cuando |
|---|---|---|---|---|
| 1 | Activar la captura prospectiva por la vía Releases (`NWP_CAPTURE`, `NWP_ARCHIVO=release`) y un `METEO_LEDGER` persistente | S | **Dueño** | 7 días seguidos con ≥2 capturas programadas al día y la auditoría F0 sin aviso de inactividad |
| 2 | Regenerar `RELEASE_STATUS.json`, `RELEASE-NOTES` (ES/EN) y `ROADMAP` con lo realmente publicado | S–M | Equipo propone, dueño aprueba | Ninguna contradicción entre estado declarado y sitio público |
| 3 | Redesplegar Render y pasar la paridad a comprobar el commit | M | **Dueño** (Render) | El core de Render trae los bloques de `main` (p. ej. `orografia`) y la paridad falla si va por detrás |
| 4 | Investigar los fallos de despliegue en Pages y ajustar el README a la cadencia real | M | Equipo | 0 fallos de artefacto en 14 días; README con la cadencia medida |
| 5 | Fecha de activación o retirada para cada elemento inerte | S (decisión) | **Dueño** | Tabla en `ROADMAP` con decisión y fecha para cada uno |
| 6 | Persistir pares radar–pluviómetro (#21) y publicar el pareo boya/modelo (#8) | M | Equipo | `bias.n > 0` tras una semana; un caso `PAIRED` documentado |
| 7 | Aligerar el repositorio: capturas y datos voluminosos a Releases | M | Dueño y equipo | `docs/` por debajo de 15 MB |
| 8 | Fijar acciones por SHA y contacto genérico en el `User-Agent` | S | Equipo | 0 `uses:` sin SHA |

## Qué no hacer ahora

- No abrir nuevas líneas en sombra, simulación o laboratorio hasta decidir el paso 5.
- No publicar la v0.7 mientras el estado declarado contradiga lo publicado.
- No presentar las pruebas en verde como validación científica: son integridad y contratos, no habilidad predictiva.
- No subir la frecuencia de los cron para compensar los fallos de despliegue sin entender antes su causa.

## Límites de esta evaluación

No se pudieron leer los valores de las variables de Actions ni los logs de Render (el proxy lo impide), así que el historial de despliegues de Render y la causa de los cron omitidos quedan sin confirmar. No hubo pruebas con usuarios ni en dispositivo físico.
