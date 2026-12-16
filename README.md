# MeteoPortinatx

**Español** · [English](README.en.md)

### Meteorología de proximidad. Del Mediterráneo al Pirineo.

El tiempo no se comporta igual a ambos lados de una montaña, ni dentro y fuera de una cala. Una tormenta puede pasar cerca de Portinatx sin dejar lluvia y transformar las condiciones del mar; en la Cerdanya, una inversión térmica puede separar la lluvia de la nieve en unos cientos de metros.

**MeteoPortinatx es un observatorio meteorológico experimental de código abierto** que combina observaciones, predicción numérica y conocimiento del territorio para interpretar esas diferencias. Su propósito es convertir información dispersa en una lectura útil de la situación, sin ocultar la incertidumbre ni confundir una hipótesis con una medición.

[**Abrir observatorio**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pirineo](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decidir](https://bionic0x.github.io/meteoportinatx/decidir/) · [Rutas](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Herramienta de apoyo, no servicio oficial de alertas. Los avisos de las autoridades prevalecen. Un dato desconocido no equivale a ausencia de peligro.

## El observatorio

| Dominio | Qué permite estudiar |
|---|---|
| **Portinatx e Ibiza** | Convección, lluvia, radar, viento, frentes de racha, oleaje, boyas, nivel del mar y corrientes. La observación regional se distingue de las condiciones dentro de la cala. |
| **Pirineo oriental** | Cerdanya, Capcir, Andorra y extensión hacia Haute-Ariège: perfiles atmosféricos, relieve, inversiones, fase de precipitación, nieve, viento en altura, estaciones y ensembles. |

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
| **Nieve y esquí** | Previsión por estación, cotas de nieve, cimas, collados, accesos, ventanas orientativas de innivación y 17 áreas de esquí del motor. El parte de estaciones y forfaits es opcional: depende del agente y de datos publicados. Los boletines oficiales de aludes se remiten o transcriben, no se sustituyen. [Consola](docs/PIRINEO-V2-CONSOLA.md) |
| **Planificador GPX** | Meteorología por tramo y hora estimada, sin subir el recorrido a un servidor. Rejilla AROME HD de 48 h, 0,05°, bloques de 3 h: hasta 176 celdas, 128 si falla la extensión norte. Pages puede reutilizar ICON-EU del mismo ciclo como respaldo sin mezclar proveedores. [Contrato y límites](docs/RUTAS-PIRINEO.md) |
| **Perfil atmosférico** | Temperatura, humedad, viento, hodógrafa, cizalladura y niveles de presión. Se excluyen niveles bajo el terreno; los índices experimentales no están calibrados localmente. |
| **Climatología y relieve** | ERA5-Land 1991–2020 para 34 puntos, contexto percentilar de precipitación, orografía fina y diagnóstico de cubetas. Un reanálisis no es una estación. [Fuentes](docs/CATALOGO-FUENTES.md) |
| **Archivo NWP** | Congelación prospectiva de deterministas, ensembles y perfiles; identificación de ciclos, integridad SHA-256 y análisis de deriva y convergencia entre pasadas. [NWP-05](docs/NWP-CAPTURA.md) · [NWP-EVO](docs/NWP-EVOLUCION.md) |
| **SEPI y GEO** | Investigación reproducible sobre inviernos excepcionales, persistencia, regímenes atmosféricos, relieve y nieve. No genera probabilidades estacionales validadas. [SEPI](docs/SEPI.md) · [GEO](docs/SEPI-GEO-05.md) |
| **Paquetes de zona** | Capturas verificables, instalación y generación de informes HTML sin conexión. [Guía](docs/ZONAS-MODULARES.md) |

La nueva consola del Pirineo es la entrada principal definida en el repositorio desde el 16 de diciembre de 2026. La [consola clásica](https://bionic0x.github.io/meteoportinatx/pirineo/clasica/) se conserva; la antigua ruta `/pirineo/v2/` redirige a la principal. El parte de esquí a diez días se puede instalar mediante `python3 src/pirineo_esqui.py instalar parte.json`; su agente no forma parte del despliegue automático.

## Estado operativo · 16 de diciembre de 2026

| Capa | Estado y evidencia |
|---|---|
| Código | Aplicación y API 0.6.0; motores 0.6.1. La rama de desarrollo contiene cambios posteriores sin declarar una nueva release. |
| GitHub Pages | Publicación por snapshots, no streaming. El intervalo programado de seis horas no está garantizado: entre el 10 de noviembre y el 7 de diciembre se observaron unas dos publicaciones diarias y huecos de hasta 39,5 h. Consultar la emisión de cada vista. |
| Render Free | Despliegue LIVE confirmado en la API de Render el 16 de diciembre, 20:23 CET, commit [8c65850](https://github.com/bionic0x/meteoportinatx/commit/8c6585018e248eebe6c1bcec9fe1981e1f0b8c00). Es anterior a los últimos cambios de main. No se ha revalidado HTTP de extremo a extremo. |
| Disponibilidad | Render puede dormir, devuelve errores durante la inicialización y utiliza almacenamiento efímero. Autodespliegue desactivado; sin health check configurado en el servicio pese a estar definido en el blueprint. |
| NWP-05 / EVO | Capturas reales iniciadas el 15 de diciembre; archivo público en Releases mensuales. Objetivo de cadencia de dos horas, con relanzamiento encadenado y cron de respaldo; continuidad no demostrada. Solo ciclos OK alimentan la comparación entre pasadas. |
| Verificación científica | Ledger, CRPS, métricas por episodio y comparación con persistencia implementados; no constituyen una calibración fuera de muestra demostrada. Archivo de pares radar–pluviómetro preparado, pendiente de activación y acumulación instrumental. |
| Persistencia privada | Destino duradero y ciclo supervisado aún pendientes de instalación o verificación. Las plantillas y los workflows no equivalen a ejecución efectiva. |
| Calidad | CI en Python 3.10/3.11, JavaScript, navegador, compilación e integridad SHA-256. Consultar [Actions](https://github.com/bionic0x/meteoportinatx/actions) para el resultado de cada commit. |

El archivo NWP público conserva respuestas y derivados sin sobrescribir; no es un almacén para información privada. El puente de lectura mediante `METEO_BACKEND_URL` es opcional y debe recurrir a un conjunto coherente de snapshots si el backend falla. No se garantiza vigilancia permanente ni entrega de alertas.

## Fuentes y confianza

La consola pirenaica integra AEMET, Meteocat XEMA y Météo-France DPObs. Una publicación del 11 de noviembre de 2026 incluyó observaciones de las tres redes y del archivo horario francés; la disponibilidad posterior depende de los proveedores, las credenciales y la frescura de cada medición. Los visores de radar y satélite pirenaicos son externos: comprueba su cobertura y antigüedad. En RainViewer, la hora del mosaico no garantiza la hora de cada radar.

[**ClimayNievePirineos**](https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm) es una red privada no oficial cuyo autor permite difundir datos citando la fuente o enlazando la estación. El artículo no establece una frecuencia máxima de consultas automáticas. El conector conserva actualmente un control de activación propio del proyecto: `permisos/cnp.json` o, solo en local privado, `CNP_PERMISSION_VERIFIED=1`; no es una prohibición expresada en el artículo. [Registro de condiciones](docs/CNP-PERMISO-20261111.md).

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
python3 scripts/integrity.py --check
```

También se pueden crear plantillas de perfiles, instalar paquetes y consultar evidencias con `zone template`, `zone install` y `evidence`. [Comandos y contratos](docs/ZONAS-MODULARES.md).

## Por dentro

| Componente | Función |
|---|---|
| `src/portinatx_degen.py` | Motor costero: radar, observaciones, avisos, mar, modelos y forense privado. |
| `src/pirineo.py` y `src/pirineo_meta.py` | Motor de montaña: relieve, perfiles, nieve y ensembles. |
| `src/atmospheric_core.py` | Núcleo atmosférico compartido; la paridad cubre solo el bloque probado con entradas sintéticas. |
| `src/nowcast.py` y `src/nowcast_backend.py` | Orquestación, servidor local y backend de lectura. |
| `src/public_fetch.js` | Carga coherente por dominio y alternativa estática. |
| `src/pirineo_app.html`, `src/pirineo_clasica.html` y `src/pirineo_esqui.py` | Consola del Pirineo con la pestaña Nieve y esquí y consola anterior; contrato, validación e instalación del parte de esquí. |
| `src/route_engine.js` y `src/pirineo_ruta.html` | Planificador GPX privado en navegador. |
| `scripts/build_site.py`, `scripts/build.py` y `scripts/integrity.py` | Sitio, aplicación portátil e integridad SHA-256. |
| `scripts/nwp_capture.py` y `scripts/nwp_archivo_release.py` | Captura prospectiva de pronósticos (NWP-05) con verificación del ciclo de cada modelo y archivo en Releases que nunca sobrescribe. |
| `scripts/nwp_evolucion.py` | Evolución de las predicciones entre pasadas: deriva, vaivén y convergencia por nivel, variable y punto, con viento vectorial (experimental; [NWP-EVO](docs/NWP-EVOLUCION.md)). Análisis tras capturas válidas mediante `nwp-evolucion.yml`. |
| `tests/` | Regresiones sintéticas de motores, interfaces y contratos. |

CI comprueba Python 3.10 y 3.11, pruebas JavaScript, integridad y construcción de la aplicación portátil. Las pruebas sintéticas no calibran un pronóstico ni garantizan la disponibilidad de fuentes externas.

El repositorio también configura siete [divisiones de agentes Codex](docs/agency-agents.md): datos, geoespacial, backend, operaciones, calidad, interfaz y seguridad. Son perfiles para sesiones compatibles; no crean agentes persistentes ni programan trabajo por sí solos. Para Claude Code hay además un agente propio, `parte-esqui-pirineo` (`.claude/agents/`).

[Arquitectura](docs/ARQUITECTURA-UNIFICADA.md) · [Notas de versión](docs/RELEASE-NOTES.md) · [Evaluación y hoja de ruta](docs/EVALUACION-MODELO-USOS-POTENCIAL.md) · [Zonas modulares](docs/ZONAS-MODULARES.md) · [Paridad de algoritmos](docs/PARIDAD-ALGORITMOS.md)
