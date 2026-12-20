# MeteoPortinatx

**Español** · [English](README.en.md)

### Meteorología de proximidad. Del Mediterráneo al Pirineo.

El tiempo no se comporta igual a ambos lados de una montaña, ni dentro y fuera de una cala. Una tormenta puede pasar cerca de Portinatx sin dejar lluvia y transformar las condiciones del mar; en la Cerdanya, una inversión térmica puede separar la lluvia de la nieve en unos cientos de metros.

**MeteoPortinatx es un observatorio meteorológico territorial y un laboratorio de investigación de código abierto.** Integra observaciones, predicción numérica, geografía física y herramientas de verificación para comprender el tiempo a escala local. Desde la costa de Ibiza hasta las estaciones del Pirineo, su propósito es transformar datos dispersos en evidencia útil para decidir y, después, comprobar qué ha acertado el pronóstico.

[**Abrir observatorio**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pirineo](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decidir](https://bionic0x.github.io/meteoportinatx/decidir/) · [Rutas](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Herramienta de apoyo, no servicio oficial de alertas. Los avisos de las autoridades prevalecen. Un dato desconocido no equivale a ausencia de peligro.

## Estado del proyecto · 20 de diciembre de 2026

**Última versión publicada comprobada: [v0.7.1](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.1).** El candidato de software 0.7.2 está preparado en `main` ([#651](https://github.com/bionic0x/meteoportinatx/pull/651)), pendiente de tag y aceptación exactos. La aceptación técnica de un SHA no acredita capacidad predictiva ni disponibilidad continua.

| Línea | Estado y evidencia |
|---|---|
| Observatorio público | Servicio por snapshots; comprobar fuente, hora y frescura antes de usarlo. |
| 0.7.2 · ALP | Metadatos de candidato integrados. `TAG_AND_ACCEPTANCE_REQUIRED`; no nueva publicación comprobada. |
| 0.7.3 · NEXUS | [#658](https://github.com/bionic0x/meteoportinatx/pull/658) abierto, integración posterior a 0.7.2; sin activación de proveedores ni cambios de pesos. |
| 0.8.0 · GEO-OBS / H11 | [Rama experimental](https://github.com/bionic0x/meteoportinatx/tree/release/0.8.0-dev) y [puerta #501](https://github.com/bionic0x/meteoportinatx/issues/501). Investigación aislada; no release ni autorización de despliegue. |
| Satélite | MTG LI [#652](https://github.com/bionic0x/meteoportinatx/pull/652) y FCI [#654](https://github.com/bionic0x/meteoportinatx/pull/654) abiertos; verificador NASA VIIRS [#669](https://github.com/bionic0x/meteoportinatx/pull/669) integrado en main. Sin cobertura operativa demostrada. |
| Aceptación | [#500](https://github.com/bionic0x/meteoportinatx/issues/500): GO técnico del SHA histórico certificado; **NO GO operativo/predictivo**, `operational_release_ready=false`. |

[Qué hace el observatorio](#el-observatorio) · [Herramientas](#herramientas-y-líneas-de-trabajo) · [Resultados científicos](#laboratorio-científico--evidencia-reproducible) · [Estado operativo](#estado-operativo--20-de-diciembre-de-2026) · [Hoja de ruta](#prioridades-y-puertas-de-aceptación) · [Instalación](#en-marcha-en-tu-equipo)

<details>
<summary>Hitos de referencia del 19 de diciembre (evidencia histórica)</summary>

| Hito comprobado | Evidencia |
|---|---|
| ALP RC4: reconstrucción retrospectiva de M0/M1 | 92 horas comunes AROME (46 por estación), 8 objetos originales verificados y nuevo recibo privado con lectura de retorno |
| H10: replay termodinámico IFS72 | 5 ZIP originales restaurados, 223 campos decodificados, 38 simulaciones completas de 72 h |
| H10: sensibilidad física | 190 ensayos de retención, 342 de estado inicial, 90 de nieve natural/producida, 180 de estabilidad y 950 de SWE × retención, incluidos sus controles |
| METEOREGIONAL | Motor experimental 5D integrado; 27 originales regionales verificados en Drive; restauración solar de 2 nodos y 8 teselas DEM |
| GEO-OBS | Muestra raster CDSE autenticada; CMEMS catálogo y contrato diagnóstico; openEO en investigación |
| Continuidad | 18 semillas ALP migradas a Release de archivo, SHA-256 en publicación y backend Render Free con paridad verificada para su revisión desplegada |

</details>

## El observatorio

| Dominio | Qué permite estudiar |
|---|---|
| **Portinatx e Ibiza** | Convección, lluvia, radar, viento, frentes de racha, oleaje, boyas, nivel del mar y corrientes. La observación regional se distingue de las condiciones dentro de la cala. |
| **Pirineo oriental** | Cerdanya, Capcir, Andorra y Haute-Ariège: perfiles atmosféricos, relieve, inversiones, fase de precipitación, nieve, viento en altura y ensembles. Dominio científico de referencia de SEPI. |
| **Pirineo central** | Val d'Aran y Alta Ribagorza (Benasque), incorporados como dominios activos de comparación en el código. Tena y Jacetania permanecen preparados, no activos. |

Los dominios comparten adquisición modular, contratos de datos, trazabilidad y un núcleo atmosférico con controles de terreno y unidades. Los diagnósticos propios de cada territorio conservan sus requisitos físicos. La paridad completa no se presupone: se documenta y se prueba por algoritmo. [Arquitectura](docs/ARQUITECTURA-UNIFICADA.md) · [Paridad](docs/PARIDAD-ALGORITMOS.md) · [Zonas](docs/ZONAS-MODULARES.md).

## De la observación a la decisión

**Observar.** Identificar qué se ha medido, dónde, cuándo y con qué cobertura. Una boya distante o una estación caducada no representan necesariamente las condiciones locales.

**Interpretar.** Contrastar modelos deterministas y ensembles con el relieve, la exposición y las observaciones disponibles. Distinguir la evolución entre pasadas de la habilidad predictiva demostrada.

**Decidir.** La vista [Decidir](https://bionic0x.github.io/meteoportinatx/decidir/) organiza la evidencia para cinco situaciones: vivienda junto a torrente, embarcación o amarre, segunda residencia, esquí y montaña, y análisis meteorológico. Separa avisos oficiales, observaciones y diagnóstico propio; no prescribe evacuaciones ni navegación.

**Aprender.** Conservar pronósticos antes de que se produzca el episodio y contrastarlos después con observaciones comparables. Los huecos, las exclusiones y la incertidumbre forman parte de la evidencia. La calibración prospectiva sigue pendiente. [Protocolo](docs/FORECAST-LEDGER-P0.md).

### Método METEOREGIONAL

- Separar forzamiento sinóptico, ingredientes de mesoescala, geometría del riesgo, probabilidad de impacto y severidad condicional.
- Comparar deterministas, ensembles y observaciones según escala, horizonte y disponibilidad; distinguir fracción de miembros de probabilidad calibrada.
- Priorizar radar, satélite, rayos y estaciones al acercarse el episodio; la falta de cobertura no significa ausencia de fenómeno.
- En costa: separar lluvia, rayos, rachas convectivas y mar. En montaña: resolver terreno, inversión, barlovento/sotavento, fase de precipitación y bulbo húmedo; no imponer un gradiente universal ni una relación nieve/agua fija.
- Registrar ciclo, hora de validez UTC, unidades, procedencia, cobertura, QC y motivos de abstención; publicar hora local con cambio estacional correcto. Conservar evidencia a favor y en contra de cada hipótesis.

Es el marco metodológico del proyecto, no una afirmación de que todos los diagnósticos estén implementados, disponibles o validados.

## Herramientas y líneas de trabajo

| Herramienta | Alcance |
|---|---|
| **Consolas territoriales** | Vigilancia, atmósfera, superficie, territorio, modelos, ensembles, forense y gobernanza; mar en Portinatx y nieve/esquí en Pirineo. |
| **Nieve y esquí** | Previsión por estación, cotas de nieve, cimas, collados, accesos y ventanas orientativas de innivación. A las áreas orientales se suman fichas de seis estaciones del Pirineo central: Baqueira, Cerler, Boí Taüll, Espot, Port Ainé y Tavascan. El parte de estaciones y forfaits es opcional: depende del agente y de datos publicados. Los boletines oficiales de aludes se remiten o transcriben, no se sustituyen. [Consola](docs/PIRINEO-V2-CONSOLA.md) |
| **Planificador GPX** | Meteorología por tramo y hora estimada, sin subir el recorrido a un servidor. Rejilla AROME HD de 48 h, 0,05°, bloques de 3 h: hasta 176 celdas, 128 si falla la extensión norte. Pages puede reutilizar ICON-EU del mismo ciclo como respaldo sin mezclar proveedores. [Contrato y límites](docs/RUTAS-PIRINEO.md) |
| **Perfil atmosférico** | Temperatura, humedad, viento, hodógrafa, cizalladura y niveles de presión. Se excluyen niveles bajo el terreno; los índices experimentales no están calibrados localmente. |
| **Climatología y relieve** | ERA5-Land 1991–2020 para 34 puntos, contexto percentilar de precipitación, orografía fina y diagnóstico de cubetas. Un reanálisis no es una estación. [Fuentes](docs/CATALOGO-FUENTES.md) |
| **Archivo NWP** | Congelación prospectiva de deterministas, ensembles y perfiles; identificación de ciclos, integridad SHA-256 y análisis de deriva y convergencia entre pasadas. [NWP-05](docs/NWP-CAPTURA.md) · [NWP-EVO](docs/NWP-EVOLUCION.md) |
| **SEPI y GEO** | Investigación reproducible sobre inviernos excepcionales, persistencia, regímenes atmosféricos, relieve y nieve. No genera probabilidades estacionales validadas. [SEPI](docs/SEPI.md) · [GEO](docs/SEPI-GEO-05.md) |
| **ALP Intelligence** | Laboratorio de operaciones de esquí y gemelo digital de Alp 2500: topología de pistas y remontes, exposición, microclima, previsión por perfil, innivación, conectividad, escenarios económicos y simulación del manto nival. [ALP](docs/ALP-INTELLIGENCE.md) · [RC3](docs/ALP-RC3.md) |
| **Verificación A1** | Comparación de pronósticos alineados con estaciones, ventanas temporales y QC instrumental; variantes bruta, ajustada por proveedor y corrección experimental de relieve. [Protocolo A1](docs/FORECAST-LEDGER-P0-A1.md) |
| **Paquetes de zona** | Capturas verificables, instalación y generación de informes HTML sin conexión. [Guía](docs/ZONAS-MODULARES.md) |

La nueva consola del Pirineo es la entrada principal definida en el repositorio desde el 16 de diciembre de 2026. La [consola clásica](https://bionic0x.github.io/meteoportinatx/pirineo/clasica/) se conserva; la antigua ruta `/pirineo/v2/` redirige a la principal. El parte de esquí a diez días se puede instalar mediante `python3 src/pirineo_esqui.py instalar parte.json`; su agente no forma parte del despliegue automático.

<details>
<summary>Investigación aplicada histórica y detalles de implementación (hasta el 19 de diciembre)</summary>

## Investigación aplicada: del pronóstico al territorio

**ALP Intelligence** reutiliza GEO-05 y el motor meteorológico existente; no constituye un segundo motor independiente. Su gemelo digital combina relieve, geometrías candidatas de pistas y remontes y campos meteorológicos congelados. La vista 3D y los controles temporales permiten examinar exposiciones y escenarios, no certificar itinerarios abiertos ni el estado de una pista. El módulo H9 simula agua equivalente, compactación, fusión, retención y nieve artificial bajo condiciones iniciales explícitas; no mide el manto existente ni acredita producción real. [Gemelo digital](docs/ALP-TWIN-CONSOLIDATION.md) · [H9](docs/ALP-H9-SNOWPACK.md).

RC3 ya está integrado (PR [#226](https://github.com/bionic0x/meteoportinatx/pull/226)); sus cinco workflows de comprobación terminaron correctamente. El ensayo integral documentado restauró 192 perfiles, 15.707 vértices y 240 horas. La adquisición piloto XEMA registró 3.865 filas, de las cuales 19 llevaban QC V explícito. El archivo privado en Drive ha superado la inicialización con lectura de retorno ([50086603199](https://github.com/bionic0x/meteoportinatx/actions/runs/50086603199)) y una operación completa de actualización y restauración ([50086921980](https://github.com/bionic0x/meteoportinatx/actions/runs/50086921980), `remote_readback_verified=true`). Se acredita una operación real, no aún la continuidad del calendario ni una release operacional.

**RC4 — contraste científico y auditoría.** El piloto incluye cuatro estaciones XEMA, entre ellas la Tosa d'Alp (2.478 m). Compara temperatura y bulbo húmedo mediante modelo bruto, gradiente fijo e interpolación vertical, según la variable y sobre muestras comunes. IFS025 produjo 71 intervalos horarios por variable y punto; las variantes completas de T y Tw solo coincidieron en Malniu y Cadí Nord. GFS025 devolvió campos de superficie nulos. Ninguna de las 2.986 filas XEMA dirigidas a las variables del piloto tenía QC V explícito: todavía no hay pares maduros. [RC4 ciencia](docs/ALP-RC4-SCIENCE.md).

RC4 añade escenarios de balance de masa nival y economía vinculada a declaraciones fechadas de operadores. La auditoría de navegador pasó a 1.280, 390 y 320 píxeles sin desbordamiento de documento ni errores en el flujo probado. Detectó un cuello de botella de 125,6 ms de mediana por redibujado síncrono a anchura móvil en CI; el código incorpora después optimizaciones de terreno y nuevas pruebas de rendimiento, aún pendientes de acreditar en esta revisión. No es una medición en teléfono real, certificación WCAG ni pentest. [Escenarios y auditoría](docs/ALP-RC4-SCENARIOS-AUDIT.md).

**A1** amplía la verificación prospectiva con identidad de estación, procedencia de ciclo, ventanas UTC, variantes de predicción y referencias congeladas. Los pilotos de adquisición y restauración están separados del ledger oficial; el scoring experimental informa de errores y denominadores, no de habilidad certificada. La climatología candidata 2015–2024 tiene una compuerta de versión de fuentes: su cobertura no basta para admitirla como referencia. [Archivo A1](docs/FORECAST-LEDGER-P0-A1-ARCHIVE.md) · [Scoring](docs/FORECAST-LEDGER-P0-A1-SCORING.md) · [Climatología](docs/FORECAST-LEDGER-P0-A1-CLIMATOLOGY.md). A1.5c conserva el paquete histórico original y audita la cobertura con 5, 8 y 10 años válidos por celda; los cambios de hash de dos archivos siguen sin resolución semántica. A1.5d añade el diagnóstico de IFS025 ENS (51 miembros), GEFS (31) e ICON-EU EPS (40), con controles de procedencia, conjunto completo de miembros y acumulados de tres horas. Las primitivas CRPS, Brier y BSS se prueban sintéticamente; las fracciones de miembros no son probabilidades calibradas. [Revisión de versiones](docs/FORECAST-LEDGER-P0-A1-CLIMATOLOGY-REVIEW.md) · [Ensembles](docs/FORECAST-LEDGER-P0-A1-ENSEMBLES.md).

**GEO-05 y SEPI** amplían el análisis hacia Ax 3 Domaines y un dominio orográfico occidental separado. Los resultados orientales no se extrapolan a Aran, Benasque o el resto del Pirineo sin validación propia. [Ax](docs/GEO05-AX-3-DOMAINES.md) · [Relieve occidental](docs/PIRINEO-RELIEVE-OESTE.md).

**ALP H10 — laboratorio de nieve, recursos y decisiones.** Las fusiones [#269](https://github.com/bionic0x/meteoportinatx/pull/269) y [#278](https://github.com/bionic0x/meteoportinatx/pull/278) consolidan el control de innivación con histéresis y restricciones hidráulicas/eléctricas, la optimización discreta de sectores, la verificación prospectiva de espesor y SWE a 24/48/72 h, el historial fechado de declaraciones de operadores y el optimizador de calendario de esquí a diez días con presupuesto. El replay acoplado H10-RC1 conserva el estado horario del manto y depósito y comprueba balances de masa, agua y producción. Los módulos de optimización y verificación son independientes: no se presupone su acoplamiento automático al replay. Los escenarios usan entradas explícitas y pruebas sintéticas; no acreditan nieve real, tarifas vigentes, control autónomo de cañones ni habilidad predictiva.

**Cobertura atmosférica.** En el refresco privado RC3 [50160296886](https://github.com/bionic0x/meteoportinatx/actions/runs/50160296886), GFS obtuvo 20.900/20.900 horas-pista utilizables en Masella y 13.200/13.200 en La Molina; ECMWF IFS025 obtuvo 0 en ambas. El QC vertical explícito quedó integrado en [#264](https://github.com/bionic0x/meteoportinatx/pull/264). Las pruebas aisladas de perfiles ICON-EU y AROME HD ([#279](https://github.com/bionic0x/meteoportinatx/pull/279)), el contraste ICON-EU del piloto RC4 ([#281](https://github.com/bionic0x/meteoportinatx/pull/281)) y la sonda de cobertura radiativa ([#275](https://github.com/bionic0x/meteoportinatx/pull/275)) amplían el laboratorio, no sustituyen proveedores en producción. La cobertura real, la procedencia de ciclo y el emparejamiento instrumental siguen siendo puertas independientes; la radiación solar terrestre no sustituye a la onda larga descendente.

**Archivo A1 y resiliencia.** [#273](https://github.com/bionic0x/meteoportinatx/pull/273) integra una copia incremental de paquetes A1 a Drive, con cron de tres horas, objetos inmutables, recibos por captura y restauración en otro runner. La recurrencia y la restauración de la campaña oficial siguen sin acreditarse aquí. [#274](https://github.com/bionic0x/meteoportinatx/pull/274) evita que un HTTP 429 regional bloquee toda Pages: la zona afectada publica UNKNOWN sin reutilizar un informe antiguo como actual. [#277](https://github.com/bionic0x/meteoportinatx/pull/277) admite rutas radar RainViewer con hash; [#276](https://github.com/bionic0x/meteoportinatx/pull/276) valida GeoTIFF antes de decodificar batimetría. Las correcciones requieren comprobar el siguiente snapshot publicado.

**Seguridad y continuidad.** [#280](https://github.com/bionic0x/meteoportinatx/pull/280) corrige dos interpolaciones inseguras en workflows; la revisión de permisos de escritura desde PR continúa en [#259](https://github.com/bionic0x/meteoportinatx/issues/259). [#282](https://github.com/bionic0x/meteoportinatx/pull/282) incorpora preservación y verificación SHA-256 de 18 semillas ALP que caducan el 16 de enero de 2027; [#283](https://github.com/bionic0x/meteoportinatx/pull/283) implementa la restauración desde la Release de archivo. La migración de los 15 workflows (27 descargas de artefactos y dos descargas REST) ya está integrada y las 18 semillas se han restaurado desde la Release con verificación SHA-256. [#286](https://github.com/bionic0x/meteoportinatx/pull/286) genera la lista de integridad en publicación a partir de archivos versionados y registra el commit exacto; no se mantiene una lista redundante en Git.

</details>

## Laboratorio científico · evidencia reproducible

Los resultados siguientes pertenecen a campañas congeladas de investigación. **CI sintética, conservación numérica, reproducción de originales y habilidad predictiva observada son cuatro niveles distintos de evidencia.** Se mantienen los estados UNKNOWN, denominadores comunes y referencias de fuente; no se convierten simulaciones en observaciones ni fracciones de ensemble en probabilidades calibradas.

### ALP RC4: meteorología alineada con estaciones

El piloto de perfiles XEMA conserva respuestas originales, coordenadas nativas, ciclo solicitado y comprobación posterior, ventanas UTC, presión y QC de cada variable. [Captura del 19 de diciembre](https://github.com/bionic0x/meteoportinatx/actions/runs/50512711271): 11 de 15 peticiones, 8 objetos (6 hashes únicos), archivo y lectura de retorno verificados. Los 252 intervalos candidatos de interpolación vertical resultaron nulos: AROME DP/Z3 y GFS DP se encontraban bajo la superficie modelizada; GFS Z3 carecía de un nivel inferior válido. GFS025 devolvió temperatura, humedad, presión y viento de superficie ausentes; ICON-EU no completó la identificación del ciclo y Z9 falló por transporte. No se atribuye el fallo a una cuota HTTP 429 sin evidencia.

- **M0/M1 y perfil vertical:** [#462](https://github.com/bionic0x/meteoportinatx/pull/462) separa temperatura nativa y gradiente fijo de 6,5 K/km de la interpolación física. No se extrapola bajo terreno ni se amplía la separación máxima de 1.500 m. [#468](https://github.com/bionic0x/meteoportinatx/pull/468) valida nuevas referencias selladas.
- **Replay privado:** [#467](https://github.com/bionic0x/meteoportinatx/pull/467), [ejecución 50518051245](https://github.com/bionic0x/meteoportinatx/actions/runs/50518051245), 92 horas comunes raw/fixed (46 DP y 46 Z3), 8 objetos verificados, nuevo resultado con SHA-256 y readback. Es una reconstrucción retrospectiva; el sello original no acredita tiempo prospectivo independiente. No hay observaciones emparejadas ni score válido.
- **Terreno y observaciones:** M2/M3 incorporan diagnósticos candidatos de TPI, exposición Sx y correcciones microclimáticas; no se mezclan denominadores ni se admite Tw observado hasta certificar la referencia de presión ([#397](https://github.com/bionic0x/meteoportinatx/pull/397)). Las primeras ventanas del replay maduran entre el 21 y el 23 de diciembre; aún falta QC V, comparación sobre soporte común y validación fuera de muestra.
- **GFS nativo NOAA:** [#471](https://github.com/bionic0x/meteoportinatx/pull/471) propone un piloto GRIB2 de 0,25°, ciclo 19/12 06 UTC, tres peticiones acotadas (+12/+15/+18 h), seis campos de superficie, ecCodes y archivo privado. CI y descarga real pendientes; no es proveedor operativo ni produce medias horarias.

### H10: nieve, energía e innivación

El laboratorio evoluciona del balance H9 a un núcleo de entalpía que conserva masa y energía, con radiación de onda corta y larga, flujos turbulentos, fusión/recongelación, almacenamiento líquido, drenaje y deposición natural/producida. Los módulos de densidad y volumen, reservorio, despacho hidráulico y transporte de masa/entalpía separan explícitamente sus balances. La estabilidad atmosférica y el viento débil tienen políticas experimentales opcionales, no cambios calibrados por defecto.

**Reconstrucción IFS72:** ciclo 18/12/2026 06 UTC, cinco archivos privados, 125 campos atmosféricos + 48 radiativos + 50 de precipitación. La diferencia de acumulados total/nieve contiene residuos de empaquetado; una optimización conjunta impone incrementos no negativos y límites de error en todos los extremos temporales. Nueve trayectorias factibles no son nueve realizaciones equiprobables. La fracción no nival no equivale automáticamente a lluvia. [#431](https://github.com/bionic0x/meteoportinatx/pull/431) · [#435](https://github.com/bionic0x/meteoportinatx/pull/435) · [#437](https://github.com/bionic0x/meteoportinatx/pull/437).

| Experimento real sobre originales congelados | Resultado y alcance |
|---|---|
| [Replay privado H10, 50511102022](https://github.com/bionic0x/meteoportinatx/actions/runs/50511102022) | 223/223 campos, 36 ensayos + 2 controles, 72 h; residuos máximos de masa 1,70e-12 kg/m² y energía 1,47e-8 J/m². Estado inicial hipotético SWE 100 mm; SWE final 107,472–107,474 mm solo nieve y 107,728–107,961 mm con líquido supuesto a 0 °C. Control 100,559 mm. |
| [Aceptación estricta H10](https://github.com/bionic0x/meteoportinatx/actions/runs/50513826949) | PASS para los 223 campos y los 38 ensayos; no certificación física ni operacional. |
| [Bulbo húmedo y viento #445](https://github.com/bionic0x/meteoportinatx/pull/445) | En la celda IFS, 34/72 horas elegibles a Tw ≤ −2 °C y 8/72 a Tw ≤ −4 °C. Despacho hipotético: 234/80 m³ y 163,8/56 t depositadas según umbral. No producción medida, ni ventana certificada por cañón. |
| [P4 retención, 50512686519](https://github.com/bionic0x/meteoportinatx/actions/runs/50512686519) | 180 ensayos + 10 controles, retención 1–8 %, dos pasos temporales. Con SWE inicial 100 mm, no hay drenaje en las hipótesis ensayadas a partir del 3 %. No es un valor universal. |
| [P4.2 estado inicial, 50515728690](https://github.com/bionic0x/meteoportinatx/actions/runs/50515728690) | 324 ensayos + 18 controles, sensibilidad al SWE inicial y contenido de frío; archivo privado verificado. |
| [Nieve natural y producida, 50516737275](https://github.com/bionic0x/meteoportinatx/actions/runs/50516737275) | 90 ensayos completos, cinco casos de producción y dos pasos temporales, originales y recibo de control restaurados; depósito seco o con 15 % líquido supuesto. Archivo privado verificado. |
| [P5 estabilidad, 50517182011](https://github.com/bionic0x/meteoportinatx/actions/runs/50517182011) | 144 ensayos + 36 controles neutros, aceptación numérica PASS, 223 campos frescos. |
| [P4.4 SWE × retención, 50517952067](https://github.com/bionic0x/meteoportinatx/actions/runs/50517952067) | 900 ensayos + 50 controles, 223 campos frescos: con SWE inicial 25 mm ninguna capacidad ensayada evita drenaje; con 50 mm el mínimo ensayado sin drenaje es 8 %, con 100 mm 2–3 % según fase, con 200/400 mm 1 %. Condicionado al ciclo y al estado inicial, no parámetro universal. |

El registro de preservación P5/P4.4 está integrado ([#474](https://github.com/bionic0x/meteoportinatx/pull/474)); la [escritura y readback 50518769294](https://github.com/bionic0x/meteoportinatx/actions/runs/50518769294) siguen pendientes al corte. Las pruebas 120/300 s cuantifican sensibilidad de paso; el cierre numérico no mide el error de pronóstico. Falta inicialización observada, calibración de albedo, densidad, intercambio y retención, y validación de SWE, espesor, temperatura y drenaje. H10 no gobierna maquinaria.

### METEOREGIONAL y GEO-05: del grid a la pista

[#319](https://github.com/bionic0x/meteoportinatx/pull/319) integra el motor experimental 5D: malla de 60 localizaciones solicitadas, IFS, ICON-EU y AROME, agregación por día local con DST, mapas de puntos sobre GLO-30, diagnósticos verticales, ensembles y soporte común. Incluye SLR/Kuchera, fase, radiación directa/difusa y horizonte, albedo, transporte conservativo de nieve móvil, viento nativo y Sx direccional, topografía de barreras y replays de Masella por activo y nodo único. Las adquisiciones experimentales son acotadas y manuales; un mapa de puntos no es interpolación espacial validada.

La red de verificación incorpora documentación instrumental XEMA, observaciones nivo-meteorológicas francesas y evidencia SMA/FEDA; identidad de estación, semántica de nieve, QC, ventanas 06 UTC y cobertura de miembros se verifican antes del score. El espesor medido no se transforma en SWE sin evidencia de densidad. Los planes previos al evento son distintos de pares maduros. El archivo regional de **27 originales** tiene readback completo ([50517894774](https://github.com/bionic0x/meteoportinatx/actions/runs/50517894774)); la migración de todos los consumidores sigue abierta.

[#449](https://github.com/bionic0x/meteoportinatx/pull/449) y [#458](https://github.com/bionic0x/meteoportinatx/pull/458) verifican la restauración solar de dos nodos y ocho teselas DEM. El original contiene 7.344 horas-miembro con cierre radiativo, pero el cálculo geométrico inicial solo completaba 6/51 miembros en Font-Romeu, Les Angles y Formiguères y 34/51 en Pal Arinsal. Se ha desarrollado la corrección de geometría nativa; no se equipara cobertura bruta a cobertura en ladera.

GEO-05 amplía Grandvalira con importador PBF offline ([#420](https://github.com/bionic0x/meteoportinatx/pull/420)), 573 candidatos congelados, 17 estratos de cota/aspecto y 11 con asociación geométrica controlada ([#456](https://github.com/bionic0x/meteoportinatx/pull/456)). [#469](https://github.com/bionic0x/meteoportinatx/pull/469) ya está integrado; el [replay 50518615071](https://github.com/bionic0x/meteoportinatx/actions/runs/50518615071) restaura dos originales privados y evalúa 28 candidatos × 72 h por modelo (2.016 horas-candidato). Soporte conjunto: IFS 1.421/2.016, ICON-EU 283/2.016, AROME France 356/2.016; AROME HD y GFS025 0/2.016. No certifica el inventario real de cañones, potencia, caudal ni producción.

### GEO-OBS / 0.8.0: observación espacial y mar

| Línea | Evidencia y puerta |
|---|---|
| GEO-OBS-01 CDSE | [E1b 50501719736](https://github.com/bionic0x/meteoportinatx/actions/runs/50501719736): cuatro productos, 15 roles y 30 ventanas raster de 32×32, autenticación y lectura verificadas; recibo preservado en Drive por [#426](https://github.com/bionic0x/meteoportinatx/pull/426). Revisión E1b y cobertura AOI pendientes; E2 no probado, linaje candidato, no observación admisible al ledger. No se archivaron los raster completos. |
| GEO-OBS-02 CMEMS | [#413](https://github.com/bionic0x/meteoportinatx/pull/413) y [#432](https://github.com/bionic0x/meteoportinatx/pull/432): catálogo de ocho identificadores y contrato de diagnóstico SST/anomalía con máscara marina y unidades. Sin descarga autenticada de subconjunto ni reactivación PORTUS. |
| GEO-OBS-03 openEO | [#441](https://github.com/bionic0x/meteoportinatx/pull/441): investigación de metadatos P2 y protocolo forense Grandvalira; no cobertura espacial validada ni promoción a producción. |

### Avances y límites · 20 de diciembre

| Línea | Evidencia y siguiente puerta |
|---|---|
| AROME nativo | [#657](https://github.com/bionic0x/meteoportinatx/pull/657) integrado en main para preservar el ZIP de 51 GRIB (849.441.966 bytes). [#663](https://github.com/bionic0x/meteoportinatx/pull/663) documenta la subida/readback de la ejecución [50642760565](https://github.com/bionic0x/meteoportinatx/actions/runs/50642760565) y propone restauración independiente desde Drive; sigue abierto. |
| AROME / ICON / IFS | [#642](https://github.com/bionic0x/meteoportinatx/pull/642) fusionado en una rama de preparación, no en main directamente. Contraste de equivalente en agua a soporte temporal explícito; [#667](https://github.com/bionic0x/meteoportinatx/pull/667) y [#671](https://github.com/bionic0x/meteoportinatx/pull/671) abiertos para ventanas comunes y soporte instrumental. Sin score certificado. |
| H11 / WFJ | [#648](https://github.com/bionic0x/meteoportinatx/pull/648) integrado exclusivamente en 0.8.0-dev: elegibilidad física y auditoría de H10/H11/persistencia sobre soporte común. [#610](https://github.com/bionic0x/meteoportinatx/pull/610) y [#653](https://github.com/bionic0x/meteoportinatx/pull/653) abiertos: memoria hidráulica y sensibilidad de malla. [#660](https://github.com/bionic0x/meteoportinatx/pull/660) fusionado en la rama experimental de malla adaptativa (no en main): operador conservativo aislado, sin acoplamiento temporal. [#672](https://github.com/bionic0x/meteoportinatx/pull/672) propone conservar SSA y memoria hidráulica, con pruebas sintéticas. Sin ganador global ni promoción física. |
| GEO-OBS / mar | [#662](https://github.com/bionic0x/meteoportinatx/pull/662) integrado en la rama nativa de investigación: replay independiente declarado de 9.687.131 bytes y 14.256 celdas empaquetadas idénticas. Se conserva el fallo original [50640373046](https://github.com/bionic0x/meteoportinatx/actions/runs/50640373046). [#674](https://github.com/bionic0x/meteoportinatx/pull/674) añade una puerta candidata de paridad SST específica de captura, con replay privado requerido; sigue abierto. No reactiva PORTUS ni certifica exactitud oceanográfica. |
| Satélite LI/FCI/VIIRS | Los PR #652/#654 describen pruebas sintéticas, sin muestra real validada; [#669](https://github.com/bionic0x/meteoportinatx/pull/669) ya integra el workflow manual de verificación Earthdata en main; no se ha comprobado una descarga autenticada. [#673](https://github.com/bionic0x/meteoportinatx/pull/673) propone el decodificador ATL24.003 y la comprobación del paquete EUMDAC 4.0.0 en la rama experimental; sin HDF5 real ni OAuth2 acreditados. Autenticación local no equivale a credenciales funcionales en CI, permiso de redistribución, cobertura ni latencia operativa. Pendientes archivo privado, restauración y replay del episodio DANA del 17–20/10. |

Los estados de fusión se refieren a las ramas indicadas. Los resultados declarados en PR e issues enlazados son referencias de auditoría, no una nueva descarga o revalidación de sus artefactos.

## Estado operativo · 20 de diciembre de 2026

| Capa | Última evidencia de referencia y límites |
|---|---|
| Código | [#651](https://github.com/bionic0x/meteoportinatx/pull/651) fusionado en main: candidato 0.7.2; v0.7.2 aún sin tag comprobable. Corte documental [6230848](https://github.com/bionic0x/meteoportinatx/commit/6230848f480345713904ad9a6b500c0f86aa9e00), incorpora #669; [CI 50645127489](https://github.com/bionic0x/meteoportinatx/actions/runs/50645127489) en cola al verificar. |
| Pages / Render Free | [#500](https://github.com/bionic0x/meteoportinatx/issues/500) registra paridad exacta del 19/12 para [79c9c648](https://github.com/bionic0x/meteoportinatx/commit/79c9c648741cce05a58d11668847d7a78a7401d3): [Pages 50532162842](https://github.com/bionic0x/meteoportinatx/actions/runs/50532162842) y [sonda 50533748005](https://github.com/bionic0x/meteoportinatx/actions/runs/50533748005), 1.735 registros SHA-256, API/CORS y ambos dominios FRESH en ese corte. No extrapolar a main actual; Render Free es efímero, sin SLA. |
| Continuidad | #500 documenta 8/10 capturas consecutivas CLOUD-03 y restauración independiente 12/12 originales; `archive.yml` y la restauración semanal siguen sin acreditar el criterio #257. No confundir archivos distintos. |
| Ciencia | #500 registra 136 pares MF MATCHED_EXPERIMENTAL de 12.477 ventanas, cero registros del ledger oficial; H10.6 tiene control sintético y restauración, no validación instrumental. |
| Fuentes sensibles | PORTUS continúa en cuarentena; LI/FCI/VIIRS en piloto. UNKNOWN ante falta de datos o permisos. |
| Seguridad | [#259](https://github.com/bionic0x/meteoportinatx/issues/259) abierto; [#636](https://github.com/bionic0x/meteoportinatx/pull/636) integrado para aislar adquisición AEMET con secretos. CI y manifiestos no sustituyen auditoría de seguridad ni validación científica. |

No se ha certificado de nuevo el despliegue en esta revisión documental. Los cortes de código, publicación, restauración y observaciones son independientes. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

<details>
<summary>Referencia operativa anterior (19 de diciembre; histórica, no actual)</summary>

## Estado operativo · 19 de diciembre de 2026

| Capa | Estado y evidencia |
|---|---|
| Código | Evidencia anterior al candidato 0.7.2; consultar estado actualizado arriba. |
| GitHub Pages | Publicación por snapshots, [50515809596](https://github.com/bionic0x/meteoportinatx/actions/runs/50515809596) completada el 19/12. Publicación de #319 [50518228573](https://github.com/bionic0x/meteoportinatx/actions/runs/50518228573) pendiente al corte. No se garantiza cadencia de seis horas ni vigilancia permanente. |
| Render Free | LIVE en [3aa1717](https://github.com/bionic0x/meteoportinatx/commit/3aa1717cefc47eb6ffd7865dd72b3d6542001ef8), #450; [paridad 50512846552](https://github.com/bionic0x/meteoportinatx/actions/runs/50512846552) PASS para ese commit. Main ha avanzado posteriormente. |
| Resiliencia | #318 limita caché y #317 retención; worker de metadatos reducido a uno. #436/#442 reutilizan generaciones Pages íntegras y vigentes sin repetir adquisición; #444/#450 mejoran arranque y admiten parcial explícito sin reemplazar una generación válida por otra incompleta. Plan Free, almacenamiento efímero, autodespliegue desactivado; no SLA. |
| NWP-05/EVO y A1 | Capturas reales, comparación entre ciclos OK, ledger y métricas experimentales. Cron de archivo privado A1 definido; serie recurrente completa, restauración independiente del ledger y calibración oficial aún no acreditadas. |
| Archivo privado | RC3 bootstrap/refresco, H10 restauración de originales, 27 ZIP regionales y replay RC4 de 92 registros con readback. Las 18 semillas ALP se restauran desde Release de archivo; son distintas del almacén privado. No garantía de archivo recurrente de todos los dominios. |
| RC4/H10 | Contratos y replays científicos integrados; cero score prospectivo certificado en la captura RC4 del 19/12. H10 conserva balances y sensibilidad, no validación observacional. |
| PORTUS / rayos | PORTUS suspendido cautelarmente; canales afectados UNKNOWN. La disponibilidad de MTG-LI y otras fuentes depende de credenciales, permisos y frescura. No se garantiza cobertura pública de rayos. |
| Calidad e integridad | CI específica y unificada de #467/#468 superadas; #471 tiene CI nueva pendiente después de corregir unidades ecCodes. SHA-256 generado en publicación (#286); no sustituye pentest, validación científica ni paridad HTTP. |

Corte revisado de código: [c2f514e](https://github.com/bionic0x/meteoportinatx/commit/c2f514e9e238288e667293a07b03e9b2e6a4e1fd), incluye #319, #469 y #474. Mediciones separadas por ejecución, no certificación de toda la rama desplegada. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

</details>

## Prioridades y puertas de aceptación

| Prioridad | Próxima puerta |
|---|---|
| P0 · 0.7.2 | Aceptación del SHA exacto y publicación del tag según [#500](https://github.com/bionic0x/meteoportinatx/issues/500); no confundir release de software con GO operativo. |
| P0 · Continuidad | Restaurar AROME desde Drive en runner limpio (#663); completar recurrencia y restore del archivo correspondiente (#257), comprobar Pages/Render y manifiesto de la revisión candidata. |
| P0 · RC4 / H10.6 | Recuperar observaciones maduras con QC y testigo temporal independiente; comparar M0–M3 y H9/H10 sobre soporte común; resolver presión y cobertura vertical (#399, #261, #480). |
| P0 · Seguridad | Conservar protecciones, permisos mínimos, originales y recibos fallidos; completar auditoría #259. |
| P1 · 0.7.3 | Reconciliar NEXUS tras publicar 0.7.2 (#658), con CI exacta y sin cambios implícitos de pesos. |
| P1 · 0.8.0 | #501: soporte espacial, validación independiente y restauración recurrente; H11/WFJ: convergencia temporal/espacial, hidráulica SSA/LWC, temperatura superficial, albedo, SWE y drenaje. |
| P1 · Satélite y mar | Validar adquisición autorizada LI/FCI/VIIRS y productos marinos, procedencia, cobertura, unidades, latencia, archivo y recuperación; replay DANA sin reconstruir pronósticos prospectivos a posteriori. |

El archivo NWP público conserva respuestas y derivados sin sobrescribir; no es almacén privado. El puente opcional `METEO_BACKEND_URL` requiere snapshots coherentes como respaldo. No se garantiza vigilancia permanente ni entrega de alertas.

## Fuentes, permisos y confianza

La disponibilidad técnica de una fuente no implica permiso para capturar, almacenar o redistribuir sus datos. PORTUS está en cuarentena cautelar: no se consulta la API interna ni se publican sus series o derivados. Los modelos marinos y otras fuentes compatibles siguen separados. La investigación privada requiere permisos específicos por producto y destino; no se reactiva desde el motor público. [Investigación privada](docs/PORTUS-PRIVATE-DRIVE.md).

La consola pirenaica integra AEMET, Meteocat XEMA y Météo-France DPObs. Una publicación del 11 de noviembre de 2026 incluyó observaciones de las tres redes y del archivo horario francés; la disponibilidad posterior depende de los proveedores, las credenciales y la frescura de cada medición. Los visores de radar y satélite pirenaicos son externos: comprueba su cobertura y antigüedad. En RainViewer, la hora del mosaico no garantiza la hora de cada radar.

[**ClimayNievePirineos**](https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm) es una red privada no oficial cuyo autor permite difundir datos citando la fuente o enlazando la estación. El artículo no establece una frecuencia máxima de consultas automáticas. El inventario incorpora 11 estaciones adicionales de Aran y Ribagorza, además de las cuatro de Andorra; su cobertura y disponibilidad no se presuponen. [OBS-NET](docs/OBS-NET.md). El conector conserva un control de activación propio del proyecto: `permisos/cnp.json` o, solo en local privado, `CNP_PERMISSION_VERIFIED=1`; no es una prohibición expresada en el artículo. [Registro de condiciones](docs/CNP-PERMISO-20261111.md).

El manual describe la intensidad de la tabla general como **máximo diario**, no como intensidad actual. El parser de páginas individuales conserva el campo `intensidad_mmh`, cuya semántica necesita verificación antes de tratarlo como instantáneo. El manual de 2014 también describe posibles subestimaciones de lluvia y viento; son advertencias orientativas que dependen de la estación, no factores de corrección universales.

## Sensores y háptica del teléfono (experimental)

La ruta `/dispositivo/` ofrece vibración opcional al subir la señal del ciclo o perderse un diagnóstico y muestra sensores compatibles con el navegador. Barómetro, termómetro e higrómetro requieren un puente nativo externo que no se incluye. Las mediciones se mantienen en el dispositivo y caducan; activar altitud requiere permiso de geolocalización. Solo funciona con la página abierta y visible: **no es una alerta push ni vigilancia continua**. La ausencia de vibración no significa ausencia de peligro. [Contrato y límites](docs/DISPOSITIVO-SENSORES.md).

## En marcha en tu equipo

Requiere Python 3.10 o superior y biblioteca estándar. Algunas fuentes necesitan credenciales opcionales, que deben mantenerse fuera de Git.

```bash
python3 src/nowcast.py selftest
python3 src/nowcast.py serve --port 8787 --portinatx-interval 300 --pirineo-interval 10800
```

Abre [localhost:8787](http://localhost:8787/) y navega a `/portinatx/`, `/pirineo/`, `/pirineo/clasica/` o `/decidir/`. El servidor local restringe la actualización al mismo origen; la API pública es de solo lectura.

Para trabajar con zonas y construir la aplicación:

```bash
python3 src/nowcast.py zone list
python3 src/nowcast.py zone plan portinatx
python3 src/nowcast.py zone plan pirineo
python3 src/nowcast.py zone fetch pirineo --output captura.zip
python3 src/nowcast.py zone inspect captura.zip
python3 src/nowcast.py zone report --pack captura.zip --output informe.html
python3 src/nowcast.py export
python3 scripts/build_site.py
python3 scripts/build.py
python3 scripts/integrity.py --check   # lista SHA-256 determinista; se publica con cada edición, no se commitea
```

También se pueden crear plantillas de perfiles, instalar paquetes y consultar evidencias con `zone template`, `zone install` y `evidence`. [Comandos y contratos](docs/ZONAS-MODULARES.md).

## Por dentro

| Componente | Función |
|---|---|
| `src/portinatx_degen.py` | Motor costero: radar, observaciones, avisos, modelos marinos y forense privado; PORTUS suspendido. |
| `src/pirineo.py` y `src/pirineo_meta.py` | Motor de montaña: relieve, perfiles, nieve y ensembles. |
| `src/atmospheric_core.py` | Núcleo atmosférico compartido; la paridad cubre solo el bloque probado con entradas sintéticas. |
| `src/nowcast.py` y `src/nowcast_backend.py` | Orquestación, servidor local y backend de lectura. |
| `src/public_fetch.js` | Carga coherente por dominio y alternativa estática. |
| `src/pirineo_app.html`, `src/pirineo_clasica.html` y `src/pirineo_esqui.py` | Consola del Pirineo con la pestaña Nieve y esquí y consola anterior; contrato, validación e instalación del parte de esquí. |
| `src/route_engine.js` y `src/pirineo_ruta.html` | Planificador GPX privado en navegador. |
| `scripts/build_site.py`, `scripts/build.py` y `scripts/integrity.py` | Sitio, aplicación portátil e integridad SHA-256. |
| `scripts/nwp_capture.py` y `scripts/nwp_archivo_release.py` | Captura prospectiva de pronósticos (NWP-05) con verificación del ciclo de cada modelo y archivo en Releases que nunca sobrescribe. |
| `scripts/nwp_evolucion.py` | Evolución de las predicciones entre pasadas: deriva, vaivén y convergencia por nivel, variable y punto, con viento vectorial (experimental; [NWP-EVO](docs/NWP-EVOLUCION.md)). Análisis tras capturas válidas mediante `nwp-evolucion.yml`. |
| `src/alp_intelligence.py`, `scripts/alp_*.py` | Laboratorio de operaciones de esquí, gemelo digital, H10, escenarios de manto, archivo RC3/RC4 y replays privados. |
| `src/ledger_a1_scoring.py`, `scripts/nwp_station_*.py` | Verificación experimental alineada con estaciones y variantes de pronóstico. |
| `tests/` | Regresiones sintéticas de motores, interfaces y contratos. |

CI comprueba Python 3.10 y 3.11, pruebas JavaScript, integridad y construcción de la aplicación portátil. Las pruebas sintéticas no calibran un pronóstico ni garantizan la disponibilidad de fuentes externas.

El repositorio también configura siete [divisiones de agentes Codex](docs/agency-agents.md): datos, geoespacial, backend, operaciones, calidad, interfaz y seguridad. Son perfiles para sesiones compatibles; no crean agentes persistentes ni programan trabajo por sí solos. Para Claude Code hay además un agente propio, `parte-esqui-pirineo` (`.claude/agents/`).

[Arquitectura](docs/ARQUITECTURA-UNIFICADA.md) · [Notas de versión](docs/RELEASE-NOTES.md) · [Evaluación y hoja de ruta](docs/EVALUACION-MODELO-USOS-POTENCIAL.md) · [Zonas modulares](docs/ZONAS-MODULARES.md) · [Paridad de algoritmos](docs/PARIDAD-ALGORITMOS.md)
