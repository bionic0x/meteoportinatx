# MeteoPortinatx

**Español** · [English](README.en.md)

### Meteorología de proximidad. Del Mediterráneo al Pirineo.

El tiempo no se comporta igual a ambos lados de una montaña, ni dentro y fuera de una cala. Una tormenta puede pasar cerca de Portinatx sin dejar lluvia y transformar las condiciones del mar; en la Cerdanya, una inversión térmica puede separar la lluvia de la nieve en unos cientos de metros.

**MeteoPortinatx es un observatorio meteorológico territorial y un laboratorio de investigación de código abierto.** Integra observaciones, predicción numérica, geografía física y herramientas de verificación para comprender el tiempo a escala local. Desde la costa de Ibiza hasta las estaciones del Pirineo, su propósito es transformar datos dispersos en evidencia útil para decidir y, después, comprobar qué ha acertado el pronóstico.

[**Abrir observatorio**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pirineo](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decidir](https://bionic0x.github.io/meteoportinatx/decidir/) · [Rutas](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Herramienta de apoyo, no servicio oficial de alertas. Los avisos de las autoridades prevalecen. Un dato desconocido no equivale a ausencia de peligro.

## El observatorio

| Dominio | Qué permite estudiar |
|---|---|
| **Portinatx e Ibiza** | Convección, lluvia, radar, viento, frentes de racha, oleaje, boyas, nivel del mar y corrientes. La observación regional se distingue de las condiciones dentro de la cala. |
| **Pirineo oriental** | Cerdanya, Capcir, Andorra y Haute-Ariège: perfiles atmosféricos, relieve, inversiones, fase de precipitación, nieve, viento en altura y ensembles. Dominio científico de referencia de SEPI. |
| **Pirineo central** | Val d'Aran y Alta Ribagorza (Benasque), incorporados como dominios activos de comparación en el código. Tena y Jacetania permanecen preparados, no activos. |

Ambos dominios comparten adquisición modular, contratos de datos, trazabilidad y un núcleo atmosférico con controles de terreno y unidades. Los diagnósticos propios de cada territorio conservan sus requisitos físicos. La paridad completa no se presupone: se documenta y se prueba por algoritmo. [Arquitectura](docs/ARQUITECTURA-UNIFICADA.md) · [Paridad](docs/PARIDAD-ALGORITMOS.md) · [Zonas](docs/ZONAS-MODULARES.md).

## De la observación a la decisión

**Observar.** Identificar qué se ha medido, dónde, cuándo y con qué cobertura. Una boya distante o una estación caducada no representan necesariamente las condiciones locales.

**Interpretar.** Contrastar modelos deterministas y ensembles con el relieve, la exposición y las observaciones disponibles. Distinguir la evolución entre pasadas de la habilidad predictiva demostrada.

**Decidir.** La vista [Decidir](https://bionic0x.github.io/meteoportinatx/decidir/) organiza la evidencia para cinco situaciones: vivienda junto a torrente, embarcación o amarre, segunda residencia, esquí y montaña, y análisis meteorológico. Separa avisos oficiales, observaciones y diagnóstico propio; no prescribe evacuaciones ni navegación.

**Aprender.** Conservar pronósticos antes de que se produzca el episodio y contrastarlos después con observaciones comparables. Los huecos, las exclusiones y la incertidumbre forman parte de la evidencia. La calibración prospectiva sigue pendiente. [Protocolo](docs/FORECAST-LEDGER-P0.md).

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

**Seguridad y continuidad.** [#280](https://github.com/bionic0x/meteoportinatx/pull/280) corrige dos interpolaciones inseguras en workflows; la revisión de permisos de escritura desde PR continúa en [#259](https://github.com/bionic0x/meteoportinatx/issues/259). [#282](https://github.com/bionic0x/meteoportinatx/pull/282) incorpora preservación y verificación SHA-256 de 18 semillas ALP que caducan el 16 de enero de 2027; [#283](https://github.com/bionic0x/meteoportinatx/pull/283) documenta la restauración desde la Release de archivo y propone migrar los 15 workflows consumidores. La migración no está incluida en el corte de código de esta revisión.

## Estado operativo · 18 de diciembre de 2026 · revisión de mañana

| Capa | Estado y evidencia |
|---|---|
| Código | Versión de trabajo **0.7.0-dev** en `main` (fuente única `src/meteo_version.py`); última release declarada 0.6.0. No hay release nueva: lo que sirva Render o Pages se verifica aparte, con fecha. |
| GitHub Pages | Publicación por snapshots, no streaming. El intervalo programado de seis horas no está garantizado: entre el 10 de noviembre y el 7 de diciembre se observaron unas dos publicaciones diarias y huecos de hasta 39,5 h. Consultar la emisión de cada vista. |
| Render Free | Despliegue LIVE confirmado el 17 de diciembre, 16:39 CET, commit [abf9bed](https://github.com/bionic0x/meteoportinatx/commit/abf9bed3380867dc663be9c4577e530c5200b039) (#237, diagnóstico probabilístico A1). Por detrás de main; HTTP de extremo a extremo no revalidado. |
| Disponibilidad | Render puede dormir, devuelve errores durante la inicialización y utiliza almacenamiento efímero. Autodespliegue desactivado; sin health check configurado en el servicio pese a estar definido en el blueprint. |
| NWP-05 / EVO | Capturas reales iniciadas el 15 de diciembre; archivo público en Releases mensuales. Objetivo de cadencia de dos horas, con relanzamiento encadenado y cron de respaldo; continuidad no demostrada. Solo ciclos OK alimentan la comparación entre pasadas. |
| Verificación científica | Ledger, CRPS, métricas por episodio y comparación con persistencia implementados; A1 amplía adquisición, matching y scoring experimental. La campaña oficial y la calibración fuera de muestra no están acreditadas. |
| Persistencia privada | Drive es el destino elegido; los workflows de ALP RC3 y A1 incorporan controles de archivo y restauración. ALP ha acreditado inicialización y restauración real en Drive; no se ha demostrado una serie recurrente completa ni restauración independiente del ledger A1. |
| ALP RC3 | Bootstrap y refresco privado verificados; QC vertical explícito: cobertura ECMWF nula en el replay citado. Continuidad del calendario y release operacional pendientes de acreditar. |
| ALP RC4 | Piloto instrumental con ICON-EU añadido; cero pares maduros en la primera captura. Validación científica pendiente. |
| ALP H10 | H10-RC1 y módulos H10.4–H10.8 integrados como laboratorio experimental; sin validación observacional ni operación autónoma. |
| PORTUS | Adquisición y redistribución pública suspendidas cautelarmente hasta verificar permisos. Los canales afectados permanecen UNKNOWN; la investigación privada tiene un adaptador aislado sujeto a autorización. [Política](docs/PORTUS-P0-2026-12-16.md) |
| Calidad | Regresión unificada [50275734496](https://github.com/bionic0x/meteoportinatx/actions/runs/50275734496) aprobada en `f4cfa40`; publicación Pages [50275734623](https://github.com/bionic0x/meteoportinatx/actions/runs/50275734623) pendiente en el momento de la revisión. CI sintética no equivale a validación científica ni a verificación HTTP. [Actions](https://github.com/bionic0x/meteoportinatx/actions). |

Corte de código revisado: [`f4cfa40`](https://github.com/bionic0x/meteoportinatx/commit/f4cfa404fd0fbf571c5dbe3775b546a730d4ca49). Prioridades abiertas: comprobar Pages y paridad Render; resolver cobertura ECMWF/GFS y QC XEMA; restaurar de forma independiente los archivos prospectivos; migrar las semillas ALP antes de su caducidad; y obtener pares maduros antes de calibrar. [Issues](https://github.com/bionic0x/meteoportinatx/issues).

El archivo NWP público conserva respuestas y derivados sin sobrescribir; no es un almacén para información privada. El puente de lectura mediante `METEO_BACKEND_URL` es opcional y debe recurrir a un conjunto coherente de snapshots si el backend falla. No se garantiza vigilancia permanente ni entrega de alertas.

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
| `src/alp_intelligence.py`, `scripts/alp_*.py` | Laboratorio de operaciones de esquí, gemelo digital, escenarios de manto y archivo RC3. |
| `src/ledger_a1_scoring.py`, `scripts/nwp_station_*.py` | Verificación experimental alineada con estaciones y variantes de pronóstico. |
| `tests/` | Regresiones sintéticas de motores, interfaces y contratos. |

CI comprueba Python 3.10 y 3.11, pruebas JavaScript, integridad y construcción de la aplicación portátil. Las pruebas sintéticas no calibran un pronóstico ni garantizan la disponibilidad de fuentes externas.

El repositorio también configura siete [divisiones de agentes Codex](docs/agency-agents.md): datos, geoespacial, backend, operaciones, calidad, interfaz y seguridad. Son perfiles para sesiones compatibles; no crean agentes persistentes ni programan trabajo por sí solos. Para Claude Code hay además un agente propio, `parte-esqui-pirineo` (`.claude/agents/`).

[Arquitectura](docs/ARQUITECTURA-UNIFICADA.md) · [Notas de versión](docs/RELEASE-NOTES.md) · [Evaluación y hoja de ruta](docs/EVALUACION-MODELO-USOS-POTENCIAL.md) · [Zonas modulares](docs/ZONAS-MODULARES.md) · [Paridad de algoritmos](docs/PARIDAD-ALGORITMOS.md)
