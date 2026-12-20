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

**Metadatos de release:** [STATUS.md generado](STATUS.md) · [evidencia operativa fechada y madurez](OPERATIONS.md) · [índice científico](SCIENCE.md). El resumen anterior es un corte editorial fechado, no un estado automático en vivo.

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

## Laboratorio científico · evidencia reproducible

El [**índice de evidencia científica (SCIENCE.md)**](SCIENCE.md) conserva los hitos históricos, ensayos ALP RC4/H10, METEOREGIONAL, GEO-OBS, WFJ/H11, comparaciones atmosféricas nativas y pilotos satelitales, con referencias a PR y ejecuciones originales. La conservación numérica y el replay no acreditan habilidad predictiva.

## Estado operativo · 20 de diciembre de 2026

Consultar [STATUS.md generado](STATUS.md) para los metadatos de release y [OPERATIONS.md](OPERATIONS.md) para mediciones fechadas de despliegue, recurrencia del archivo, matriz de madurez y puertas de aceptación. Preparación operativa y predictiva en NO GO; no se garantiza vigilancia continua ni servicio oficial de avisos.

## Prioridades y puertas de aceptación

Consultar la [hoja de ruta operativa](OPERATIONS.md#prioridades-y-puertas-de-aceptación) y las puertas [release #500](https://github.com/bionic0x/meteoportinatx/issues/500) / [investigación #501](https://github.com/bionic0x/meteoportinatx/issues/501).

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
