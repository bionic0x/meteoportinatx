# Notas de versión

## 0.8.0-dev · línea experimental en desarrollo (24-12-2026)

Trabajo consolidado en `main` sin publicar versión: `main` sigue identificándose como v0.7.3, la última publicada, y el número cambiará cuando se publique otra. Integrados `main` hasta 75c2abd4, la conservación de los recibos que caducan el 26-12, la revisión de licencias (ninguna línea aprobada), la incertidumbre de la nieve óptica y un piloto de superficie sin descargas. Sin funciones nuevas en la web pública. El motor del Pirineo calcula además una [cota de nieve en paralelo](COTA-MALLA-ESTUDIO.md#cálculo-en-paralelo), que se publica en `core.json` solo para compararla y que ninguna pantalla usa. La puerta de aceptación sigue en «no apta»: consultar [aceptación de la 0.8.0](ACEPTACION-0.8.0-ALPHA.md) y [licencias](GEO-OBS-LICENCIAS-0.8.0.md).

## 0.7.3 · preparación del candidato estable (21-12-2026)

Metadatos en revisión. Integrados NEXUS, portal bilingüe, recibos estructurados, contrato de replay DANA, contrato de restauración A1 de inventario fijo y preservación de originales nativos. Adquisición histórica DANA y repetición a 24 h no certificadas. Última publicación estable v0.7.2. Sin tag nuevo ni aceptación acreditada. Consultar [protocolo de aceptación](RELEASE-0.7.3-ACCEPTANCE.md).

## 0.7.3-dev · preparación de desarrollo (21-12-2026)

Integrados NEXUS #658, portal documental #699 y recibos estructurados de replay/restauración #700. Identificador de trabajo únicamente; la última release estable publicada sigue siendo v0.7.2. Sin tag nuevo ni acreditación de paridad en vivo, calibración predictiva o persistencia recurrente. Consultar [corte preparatorio](RELEASE-0.7.3-CANDIDATE.json).

## 0.7.0 · publicada el 20-12-2026

Tag inmutable `v0.7.0`, commit `79c9c648741cce05a58d11668847d7a78a7401d3`. Entrega de software autorizada por el titular (#500), CI unificada y Pages verificadas; paridad Render/Pages verificada en el corte independiente del 19-12. No implica validación predictiva, persistencia recurrente certificada ni sustitución de avisos oficiales. El código etiquetado conservaba los identificadores internos de desarrollo `0.7.0-dev` y última release `0.6.0`; esta discrepancia se corrige en la línea posterior, sin mover el tag.

## 0.7.2 · publicada el 20-12-2026 (UTC)

[Release v0.7.2](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.2), ID 490503462, publicada a las 23:26:54 UTC; commit etiquetado inmutable `ad1fc1009f1561ef16279a3200d123de96227e20`. CI unificada exacta [50694502735](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502735) PASS. Aceptación exacta independiente no acreditada en esta auditoría; sin promoción operativa ni científica. Incluye código de pilotos satelitales #652/#654/#669/#676/#681 y documentación #675/#677; integración de código no garantiza datos en vivo ni habilidad predictiva. [STATUS](../STATUS.md) es la vista de metadatos generada; [OPERATIONS](../OPERATIONS.md) registra evidencias fechadas de despliegue. #678 es posterior al tag.

### Candidato ALP histórico

- #618: corte temporal de recibos, XEMA escalonado, disponibilidad IFS, M2/M3 y bulbo húmedo experimentales.
- #619/#639: evidencia nativa AROME, robustez de ingestión y transporte, UI y referencias inmutables de acciones.

No activa automáticamente adquisiciones ni modelos experimentales. Requiere CI, despliegues y tag exactos; sin certificación predictiva.

## 0.7.1 · publicada el 20-12-2026

Tag inmutable `v0.7.1`, commit `29b9485a94456125815a0656adcde094422c8332`, publicado 14:23:09 UTC. El texto de aceptación siguiente es histórico.

- #585: 12 pruebas sintéticas SWE ±20 %, no calibración.
- #600: seis workflows de publicación aislados de PR.
- #589: cobertura efectiva costera, montaña 24/72 h y metaanálisis 15 días; ausencia de dato no equivale a cero.
- #603: replay solar de cuatro sitios, 51 miembros y 72 h; criterio estricto de soporte, no habilidad observacional.
- #605: reconciliación de versiones y documentación bilingüe.

La preparación del código no acredita publicación. Exigir tag `v0.7.1`, CI y verificación independiente de despliegue del commit exacto. Persistencia recurrente y validación predictiva continúan pendientes; no sustituye avisos oficiales. Los archivos científicos de Releases son evidencia, no versiones de producto. Los cortes siguientes son históricos.

**Idioma / Language:** Español · [English](RELEASE-NOTES.en.md)

> **Estado a 7 de diciembre de 2026.** La última release declarada es la **0.6.0** (11-11-2026); no hay una release nueva. Todo lo que figura bajo «Cambios en `main` tras 0.6.0» está fusionado y, salvo lo marcado como laboratorio, sombra o inerte, publicado en GitHub Pages. Evaluación completa y próximos pasos en [Estado del proyecto](ESTADO-PROYECTO-2026-12-07.md).

> **17 de diciembre de 2026 · versión unificada.** El código de `main` declara una sola versión de trabajo, **0.7.0-dev**, en `src/meteo_version.py` (antes convivían 0.6.0 y 0.6.1 escritas a mano). El sufijo `-dev` significa que **no hay release**: la última declarada sigue siendo la 0.6.0. La versión de producto 0.7 no tiene relación con el laboratorio `lab/v07`. Mientras Render no se redespliegue, la comprobación de paridad seguirá fallando (ya fallaba por commit) y ahora dirá también que el backend sirve 0.6.0.

# Cambios en `main` tras 0.6.0 (sin nueva release)

## 12 noviembre – 7 diciembre 2026: resumen por líneas de trabajo

Unos 105 PRs fusionados desde 0.6.0. Publicado en Pages:

- **Pirineo:** relieve fino, cubeta fría y carreteras (#60); modelo orográfico integrado del Ariège a Andorra (#61); Clima y Nieve Pirineos activo con permiso y atribución (#104).
- **Fase de la precipitación (experimental, en la rama de trabajo):** glaciación de la nube, fase por cota, cota de copo `null` con nube sin hielo, interacciones de föhn y bulbo húmedo y F3 con nube sin hielo; ver `docs/PIRINEO-FASE-PRECIPITACION.md`. Umbrales = HIPÓTESIS sin calibrar. Revisión 16-12: Froude con capa 700–600 hPa en puntos altos y engelante clásico separado del agua subenfriada sin capa cálida (cambia el significado de `p_engelante_segun_modelo` en F3).
- **Avisos oficiales:** ámbito por zona, cobertura por fuente, vigencia y «posible aviso» (#65).
- **Móvil y accesibilidad:** viewport, gráficas con nombre, nivel como texto y GPX con teclado (#63).
- **Decidir:** ficha de auditoría del ciclo en «Investigar el episodio» (#58); niveles en español y correcciones del triaje (#136, #138).
- **Motor costero:** el canal de lluvia ya no lee como actual el METAR del día anterior; guarda de privacidad del despliegue corregida (#136).

Preparado pero **no activado** (inerte, en sombra, simulación o laboratorio sin publicar):

- **Archivo prospectivo:** diario encadenado y campaña de 90 días (#64), archivo en Releases (#130) y su auditoría (#131), perfiles verticales (#133), captura NWP congelada por modelo y miembro (#113). La captura programada sale `skipped`: no se están acumulando datos.
- **Modelos en sombra:** AIFS ENS (#98), CMC/GEPS y MOGREPS-G (#105), tiempos del proveedor y ICON-EU-EPS (#114), ciclos contra proveedor y GRIB de DWD (#119), ledger con bulbo húmedo (#106), previsión experimental a 10 días (#107, #135).
- **Persistencia y nube:** DATA-PERSIST (#91, #96, #110), archivado en Google Drive en simulación (#112, #118).
- **Observación:** inventario OBS-NET (#99, #108), conectores Davis inertes y QC B0–B3 (#109, #115).
- **Investigación:** SEPI (protocolo, fases 01–05, Earthkit; #62, #66–#76, #78–#80, #90, #97, #134), GEO-07 (#82, #83, #85, #87–#89, #94, #100, #101), auditoría de modelos del Pirineo (#95), revisión Ante Fase D (#132), GEO-05 innivación (#122–#129), ASI-01 campos 2D/3D (#120), laboratorio v0.7 (#121, #127) y explorador de relieve GEO-06 (#81, #93, #102, #111). Sin publicar.
- **Rediseño vNext (#77):** material G0 (#84), contrato de estado visual y casos sintéticos (#86, #92).

Ninguno de estos cambios acredita habilidad predictiva calibrada.

## Detalle de lo publicado tras 0.6.0 (12–26 noviembre 2026)

### Sensores y háptica del teléfono

- Vista experimental `/dispositivo/`, sensores optativos y vibración por transición del ciclo. No sustituye avisos oficiales ni funciona como alerta en segundo plano. Ver `docs/DISPOSITIVO-SENSORES.md`.


### Pirineo: modelo orográfico integrado (experimental)

- Dominio del relieve ampliado a 42,15–43,05 N × 1,15–2,65 E (Ariège hasta Foix, Pallars, Canigó). 129 puntos de control: los 32 del motor y 97 adicionales sin previsión por punto (pueblos del Ariège, Donezan, Carol y Cerdanya; cimas de la divisoria, Montcalm–Estats, Puigmal, Cadí, Madres y Canigó; collados).
- `core.orografia.estaciones_esqui`: 17 estaciones (Grandvalira en dos sectores) con rango esquiable publicado y fracción del desnivel sobre la cota efectiva.
- 14 vías: se añaden RN20 Tarascon–Ax–L'Hospitalet, D618 Ur–Font-Romeu y D613/D25 Col de Pailhères; corregidos el Col du Puymorens (42,560 N 1,8075 E) y la Collada de Toses; N-260 Martinet–La Seu y CG-3 por el fondo de valle.
- Divisoria: en cada hora manda el perfil con precipitación y la cota más baja. La meseta de Font-Romeu (Font-Romeu, Bolquère, Odeillo, Eyne y sus estaciones) pasa a divisoria tras la nevada del 26-11.

### Pirineo: relieve fino, cubeta fría y carreteras (experimental)

- `src/pirineo_orografia.py`: cota de copo efectiva por punto (descenso por fusión con la precipitación del perfil realzada por el forzamiento orográfico lineal de Smith y Barstad; solo horas con precipitación) y mínima de cubeta fría en los fondos de la Cerdanya, la Cerdagne y el Capcir. Tablas de relieve en malla de 0,01° (~1 km) sobre un DEM de 90 m, en `src/pirineo_orografia.json`, generadas por `scripts/build_orografia_pirineo.py`.
- `src/pirineo_carreteras.py`: incidencias oficiales de SCT y Bison Futé (fallo cerrado: UNKNOWN, nunca «vía libre»); Andorra e Inforoute 66 solo enlace; exposición de 11 vías sobre la cota efectiva.
- Nuevos bloques `core.orografia`, `core.cubeta_fria`, `core.carreteras` y entradas `status` EXPERIMENTAL. Sin calibrar; no cambian avisos ni niveles. Versión del motor sin cambios (0.6.1). Ver `docs/PIRINEO-OROGRAFIA-CUBETA-CARRETERAS.md`.

### Vigilancia de la clave de Météo-France

- `credential-expiry.yml` vigila también `METEOFRANCE_KEY_EXPIRES` si se registra (opcional; los tokens del portal tienen la caducidad que se elija al generarlos).
- `meteofrance-probe.yml` y `scripts/probe_meteofrance.py` prueban `METEOFRANCE_API_KEY` contra DPObs con el conector `src/meteo_france_obs.py` (#38): código HTTP del catálogo y recuentos por estación, nunca la clave.
- Atribución de Météo-France con la hora del último dato cuando sus observaciones se usan.

### Lote de issues #7 #8 #9 #10 #11 #18 #20 #21 #23

- **#20/#21** Rayos en familia eléctrica propia: no confirman ni son confirmados por la lluvia para `alarm`; su nivel sigue visible. Escala 39/40/42/45 dBZ con 1 y 2 frames fuertes.
- **#8** Radio real de la vecindad de modelos (30,2 km, no «±17 km»). Oleaje modelo/boya solo emparejado por boya y hora (±30 min), si no `NO_COMPARABLE`. Cotas del Pirineo por vertiente norte/sur de cada punto.
- **#18/#23** `scripts/check_backend_parity.py` y workflow `backend-parity.yml` (falla si Render no sirve la versión de `RELEASE_STATUS.json`). Presencia de `AEMET_API_KEY` informada sin revelar el valor. Fuente del eje oficial (`AEMET_CAP+METEOALARM`, `SOLO_METEOALARM`, `NINGUNA`) en `core`, API y vistas.
- **#10** `src/radar_motion.py`: vector de movimiento de ecos, ETA 0–120 min con rango y `MOTION_UNKNOWN`. Sustituye a la «velocidad de acercamiento».
- **#7** `src/ledger_shadow.py`: registro en sombra opcional (`METEO_LEDGER`) de pronósticos congelados antes de su ventana. Observaciones PORTUS con `qc=UNKNOWN`, por lo que todavía no se puntúan.
- **#9** Sin acceso automático a ClimayNievePirineos salvo `CNP_PERMISSION_VERIFIED=1`.
- **#11** La vista de decisión muestra la fuente oficial y la cota de la vertiente. Protocolo de evaluación con usuarios en `docs/EVALUACION-USUARIOS-P1.md` (sin sesiones realizadas).

#### Pirineo — Sidecar climatológico ERA5-Land (experimental)

Se incorpora generador manual con pruebas sintéticas y notas informativas de lluvia a 24 h. Sin descargas reales, sin credenciales provisionadas, sin impacto en alertas ni Render Free. Pendiente validar el formato del CDS y los términos de redistribución.

### Motor del Pirineo 0.6.1 (paridad con el costero y física de montaña)

`src/pirineo.py` y `src/pirineo_meta.py` pasan de 0.3.0 a 0.6.1. El número alinea el motor de montaña con las garantías del núcleo costero 0.6.1; no indica calibración.

**Ausencia de dato = UNKNOWN, nunca 0**
- Föhn sin perfil, sin previsión en el par o sin horas comunes → `estado: UNKNOWN` y `horas: null` (antes «0 h», que se leía como «sin föhn»). Se emparejan horas por instante UTC (Open-Meteo y MET Norway) y cuenta la señal de cualquier modelo, no solo el primero (`por_modelo`).
- Valores «ahora» de un punto (T, Td, Tw, viento) → `null` si la serie no cubre la hora actual con ±90 min, en vez de tomar el valor de otra hora.
- Malla: un acumulado de 3 h con algún hueco → `null`, no la suma con huecos a 0.
- `core.fuentes_edad_min`: edad del dato servido por cada fuente con caché.

**Física de montaña**
- Perfil con la superficie del modelo: se descartan los niveles de presión bajo el terreno (p. ej. 925 hPa bajo la Cerdanya) y se añade el nivel de 2 m a la presión de superficie.
- Capa cálida sobre aire bajo cero en el fondo (lago frío): `capa_calida` (base, tope, T máx., T del fondo) y `riesgo_engelante` si hay precipitación. En ese caso no se dan cotas de nieve; antes el isocero de la capa alta ocultaba el aire bajo cero del valle.
- Metaanálisis: bulbo húmedo psicrométrico a la presión de cada estación (antes Stull a 1013 hPa, con desvíos de décimas justo en el umbral de fase). La fracción `wet_bulb_le0` solo cuenta miembros con precipitación: un día seco y frío ya no da 1,0. El umbral de fase sólida usa el mismo 0,7 °C que el motor 0–72 h.
- Inversión observada: solo se afirma con ≥300 m de desnivel y pendiente mayor que dos veces su error típico; si no, `concluyente: false` y la vista no dibuja la recta.

**Sin cambiar:** el umbral de fase sigue siendo una hipótesis sin calibrar; el enfriamiento por fusión no se modeliza; la inversión sigue mezclando cuencas; el föhn del sur no se evalúa; el motor regional (`zone_engine.py`) aún usa Stull.

### Confirmación independiente para alarm y Z–R explícita (#17)

- Ninguna observación aislada da `alarm`: cada canal observado aporta como mucho `alert` a la fusión. El rojo solo llega por confirmación independiente (grupo, raíz y familia distintos, con una observación local), por el gate de alta resolución o por el suelo del aviso oficial, que no cambia. Los motivos indican cuándo se ha aplicado el techo.
- El umbral de QPE del radar se evalúa solo con `CFG["radar_threshold_zr"]` (Marshall–Palmer, coherente con 45 dBZ). Con la relación «tropical» el `alert` saltaba ya hacia 40 dBZ; ahora sigue mostrándose solo como diagnóstico.
- Tests del canal de rayos: niveles por recuento, distancia, localidad y salto de actividad.

### Cobertura por familia y frescura uniforme (#16)

- `fuse()` exige al menos un canal observado vivo de la familia lluvia: con solo viento y mar vivos declara cobertura insuficiente, marca lluvia `UNKNOWN` y no desescala.
- Cada canal registra la hora de su dato más reciente (`data_time`). Sin hora, más viejo que `CFG["channel_max_age_min"]` o fechado en el futuro, pasa a `UNKNOWN` antes de la fusión. El eje oficial no cambia.
- Radar con la misma imagen con ecos en todos los frames → congelado, `UNKNOWN`. Frames vacíos idénticos (cielo despejado) siguen siendo válidos.
- Modelos y oleaje con todos los valores `None` → `UNKNOWN`; los huecos ya no se cuentan como 0 mm.
- `core.json`, la API pública y la vista de Portinatx muestran la edad del dato de cada canal.
- Límites de edad de partida, sin calibrar; revisar con el archivo de pronósticos (#7).

### Catálogo de fuentes y conocimiento con procedencia

- Nuevo `src/knowledge_base.py` (stdlib): catálogo de fuentes con licencia/verificación, priors marcados HYPOTHESIS, procedencia de umbrales (`THRESHOLD_PROVENANCE`; Meteoalerta Anexo 1 = `None`, sin valores inventados) y lectura validada de sidecars JSON.
- Nueva fuente `contexto` (`kind="context"`): UNKNOWN si no hay sidecar válido; no entra en la fusión ni cambia niveles. El backend no la cuenta como fuente costera utilizable.
- Pirineo: la rampa de fase de `snow_frac` pasa de 0,5 °C a 0,7 °C de bulbo húmedo (literatura de Cataluña, sin calibrar localmente) y `profile_diag` añade `tw07_m`. Las cotas heurísticas de copo/cuajado/acumulación no cambian.
- `docs/CATALOGO-FUENTES.md`. Sin sidecar real, sin conectores probados en vivo. No se ha cambiado ninguna versión.

# Release 0.6.0 — Núcleo regional compartido (11 noviembre 2026)

- Portinatx y Pirineo comparten paquetes configurables, previsión, ensembles, radar RainViewer, avisos Meteoalarm por áreas y observaciones METAR cercanas. Pirineo excluye mar.
- Informe HTML sin conexión, archivo por hash, comparación de consultas y descargas de aplicación/perfiles/paquetes desde Pages. Las interfaces territoriales especializadas siguen disponibles.
- Verificación forense local de pronósticos congelados frente a medidas revisadas: puertas temporales y espaciales, unidades y ventanas compatibles, duplicados, errores por episodio, referencia común y Brier. JSON y HTML con trazabilidad y exclusiones; sin recalibración automática.
- Cobertura completa requerida para acumulados diarios y soporte por métrica; paquetes públicos del backend identificados por manifiesto completo, conservando proyección de privacidad y carga web de una misma instantánea.
- El despliegue exige previsión útil en cada punto; las fuentes complementarias fallidas se muestran como desconocidas. No se publican datos de pruebas ni observaciones forenses privadas.
- Validación local con respuestas de prueba y navegador real. Los proveedores en vivo no se han verificado desde el entorno de desarrollo por restricciones de red. La ejecución de Actions y el despliegue de Pages se verifican por separado; Render requiere su propio despliegue.

## 13 noviembre 2026 — Paridad atmosférica dirigida por Ingeniería

- Núcleo puro `atmospheric_core` usado por Portinatx, Pirineo y el módulo descargable `atmosphere`; mismo perfil implica mismos niveles, índices, bulbo húmedo y cizalladura.
- Se excluyen niveles bajo terreno y campos con unidades desconocidas. Presión superficial real para termodinámica; alturas de cizalladura sobre el terreno. Pa/s no se convierte en m/s invirtiendo el signo. ICC exige convención vertical verificada y todos los componentes; el laboratorio web conserva las mismas restricciones.
- Conector costero conserva elevación y contexto de vecinos. Las derivadas espaciales exigen geometría y tiempos compatibles y usan separación de celdas devueltas; sin evidencia no se inventan. Froude carece de altura de obstáculo predeterminada.
- Ambas plantillas incluyen `atmosphere`; zonas personalizadas pueden descargarlo por separado. ZIP, hashes, informe y ejecutable portable admiten el módulo; lectores actuales admiten 512 entradas manteniendo límites de tamaño.
- Validación local: 357 pruebas de integración con navegador obligatorio, autotests meteorológicos, suites Node, Ruff e integridad SHA-256. Perfiles sintéticos; no acreditan calibración ni disponibilidad del proveedor en vivo.
- Agency Agents Backend, Geoespacial y Calidad aportaron revisión y código inicial; la ejecución paralela alcanzó su límite. El coordinador completó el trabajo siguiendo los perfiles de Ingeniería Backend y Frontend. Estado y pendientes en `docs/PARIDAD-ALGORITMOS.md`.

# Release 0.5.1 — correcciones de integración y seguridad

- Reparada lectura de `X-Meteo-Freshness` mediante `Access-Control-Expose-Headers`.
- Añadida `X-Meteo-Snapshot` y verificación de que cada pantalla usa una sola generación de datos, con fallback estático completo.
- Sustituida la copia indiscriminada del `core` público por una proyección explícita de campos permitidos.
- Corregidos los assets JS del servidor local y el empaquetado `.pyz`.
- Unificada versión en motores de integración, portal, manifiesto, release y documentación.
- Regenerada la tabla SHA-256 con verificación obligatoria en CI.
- Render Free desplegado como servicio experimental sin disco: su histórico forense es temporal, no durable.
- Validación ampliada a Python 3.10/3.11 y pruebas Node del puente. Los proveedores meteorológicos aún requieren verificación de campo.

## Histórico — Release 0.4.0

La sección siguiente describe **el estado histórico de la fusión 0.4.0**, anterior al despliegue de GitHub Pages y del backend Render Free. No representa el estado operativo actual.

---

# Release 0.4.0 — fusión Portinatx + Pirineo

Fecha: 10 de noviembre de 2026.

## Integración realizada

- Preservado motor costero **0.6.1** frente al adjunto anterior 0.6.0: contiene las correcciones CET/CEST y las reglas de avisos.
- Conservado motor pirenaico **0.3.0** con DEM, modelo físico 0–72 h y módulo 15 días.
- Añadida **interfaz de Portinatx** ausente en la release 0.3.0 del repositorio.
- Nuevo `src/nowcast.py` con exportación y servidor común: `/`, `/portinatx/`, `/pirineo/`.
- Estados, alertas, caches y periodicidades de los dos dominios aislados. No se acepta el riesgo de mezclar lluvia convectiva de Ibiza y nieve de montaña.
- Nuevo generador `scripts/build_site.py` con validación estricta de ambos dominios y edad de datos antes de cambiar `site/`.
- Lanzadores y aplicación `.pyz` unificados; se conservan herramientas en `src/portinatx_degen.py` y `src/pirineo.py` para acceso avanzado.
- Se preserva la secuencia DANA como histórico dentro del paquete de entrega local; el repositorio público solo incluye una síntesis sin detalles domésticos privados. El informe forense posterior tiene prioridad al interpretar el sesgo del oleaje.
- Se añaden pruebas de integración, seguridad de rutas, salida sin conexión, frescura y empaquetado en CI. Sin conexión a hosting ni workflow de despliegue.

## Sin prometer

- Un test sintético positivo no equivale a validación meteorológica en vivo.
- No existe calibración estacional de nieve por varios inviernos en esta release.
- El sistema no garantiza disponibilidad de AROME/ICON/ECMWF ni de ningún proveedor en el momento de consulta.
- La versión está preparada para desplegarse **después** de conectar un proveedor de hosting y el proceso de recolección persistente.

Véase [Arquitectura unificada](ARQUITECTURA-UNIFICADA.md) para decisiones y limitaciones.

## #32 — sin reintentos ante 429 de Open-Meteo
`portinatx_degen.http_get` ya no reintenta tras un HTTP 429 (cuota agotada): cada reintento gastaba más cuota. Falla de inmediato y el llamador sirve la última respuesta buena marcada. Los fallos transitorios (5xx, cortes) siguen con reintentos. No cierra #32: siguen pendientes la comprobación contra Open-Meteo real con cuota, el móvil real y la decisión sobre `freezing_level_height` vacío.
