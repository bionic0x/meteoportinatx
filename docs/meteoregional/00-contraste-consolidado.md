# METEOREGIONAL 2.0 · Contraste de la auditoría externa con el repositorio

**Fecha:** 16-12-2026 · **Modo:** NEXUS-Sprint, solo lectura · **Decide:** el titular. Este documento no autoriza nada.

## 0. Qué es esto

El titular recibió una auditoría externa («METEOREGIONAL — Auditoría técnica, epistemológica y operativa»). Su resumen fiel está en [`auditoria-resumen.md`](auditoria-resumen.md). La propia auditoría declara dos límites:

- evaluó un documento de instrucciones («Instrucciones.txt», 55 secciones) que **no está en el repositorio**;
- **no inspeccionó el código**, ni los despliegues, ni los tests.

Este documento cubre lo que ella no hizo: comparar sus 16 paquetes y sus 16 tests con lo que el repositorio ya tiene.

**Equipo (perfiles Ante/NEXUS, subagentes de solo lectura):**

| Informe | Perfil | Alcance |
|---|---|---|
| [A](A-datos-operacion.md) | `engineering-backend-architect` | Paquetes 01–04, 13 y 16; §5.4; T01, T05, T06, T11, T13, T14 y T16 |
| [B](B-ciencia-portinatx.md) | `meteo-convective-nowcasting-analyst` + `specialized-model-qa` | §4–6 y §8; paquetes 05–07, 09 y 10; T02, T03, T04, T12 y T15 |
| [C](C-pirineo-nieve.md) | `gis-spatial-data-scientist` | §7; paquetes 08, 11, 12 y 14; T07–T10 |
| [D](D-decision-redteam.md) | `specialized-strategic-assurance-lead` + `strategic-red-team` | Registro de decisión y desafío de la propuesta |

**Tests ejecutados por los agentes, sin red:**

- A: 188 tests de 13 módulos, OK.
- B: 99 tests en los módulos pertinentes; selftest con 1002 OK, pero sin `METEO_REQUIRE_BROWSER`, así que los tests de navegador no cuentan.
- C: 219 tests y 60 subtests, OK.

## 1. Conclusión

1. **La auditoría infravalora el repositorio.** De lo que da por ausente, buena parte ya existe con tests:
   - archivo inmutable de pronósticos;
   - hora de observación distinta de la de descarga, en la mayoría de canales (excepciones: H-04 y H-05);
   - «ausencia de datos ≠ calma»;
   - independencia por raíz de fuente;
   - fracción ensemble rotulada como «sin calibrar»;
   - vecindad espacial;
   - CRPS, POD, FAR, CSI y FSS;
   - aviso oficial como suelo que no se puede anular;
   - descarte de los niveles de presión bajo el terreno;
   - bulbo húmedo psicrométrico a la presión de la cota (presión estándar por altitud, no medida), mejor que la fórmula de Stull que propone la auditoría;
   - cotas de copo, cuajado y acumulación;
   - oceanografía con PORTUS, SOCIB HF y EMODnet;
   - la DANA del 17–20/10/2026 con regresiones F1–F13.
2. **El bloqueo real no es de diseño, es operativo.** No hay ni un par pronóstico-observación puntuable. El almacén durable no está aprovisionado, `archive.yml` sale *skipped* y la calibración no ha empezado (`RELEASE_STATUS.json`, campo `notes`). Ningún paquete nuevo cambia eso: depende de una activación del titular.
3. **La auditoría acierta en pocas cosas, y concretas.** Son el motor de outflows, la regla de independencia del superensemble de Portinatx, la mezcla de regímenes en el aprendizaje y algunas métricas que faltan. Van en la §2.
4. **Hay que rechazar** la reestructura en `meteoregional/`, los 15 agentes como componentes del producto y abrir ahora hidrología e innivación nuevas (informe D, §4).

## 2. Hallazgos verificados por el consolidador

He abierto yo mismo cada archivo citado en esta sección.

| ID | Sev. | Hallazgo | Evidencia | Recomendación | Esf. |
|---|---|---|---|---|---|
| H-01 | **P1** (roza el P0 por la regla «UNKNOWN no es cero») | La tarjeta de **peligro local** de la consola de Portinatx resume «Calma» aunque haya canales en UNKNOWN. Los desconocidos devuelven el índice −1 y no cuentan para el máximo. Ejemplo realista: radar UNKNOWN y viento OBSERVED en calma (o una observación manual NONE) dan un eje en «Calma»; solo sale «Sin verificar» si todos los canales son UNKNOWN. Lo atenúan la nota fija de la tarjeta («Ausencia de dato no es calma», `:198`) y los chips por canal, pero el nivel grande del eje dice «Calma». El backend no agrega este eje, así que no hay salvaguarda en el servidor. | `src/portinatx_app.html:726`, `:955-963`, `:198`; `src/portinatx_degen.py:2289-2301` | Si algún canal crítico es UNKNOWN, el eje debe decir «Sin verificar» o mostrar el nivel con la marca de cobertura parcial. Añadir un test de navegador. | S |
| H-02 | P1 | El **superensemble de Portinatx** da el mismo peso a cada sistema. ECMWF IFS ENS y AIFS ENS cuentan como dos sistemas, y GEFS y AIGEFS también, cuando comparten institución y análisis inicial. Pirineo ya agrupa por familia institucional. | `src/portinatx_degen.py:3627-3633`, `:3724-3726`; `src/pirineo_meta.py:39-55` | Promediar primero dentro de cada institución, como en Pirineo. Test T02. | S–M |
| H-03 | P2 | La ficha del **aprendizaje** dice contracción `n_eff/(n_eff+8)` y el código usa `n0 = 5`. | `src/portinatx_degen.py:3330` frente a `:3859` | Alinear la ficha con el código, o al revés, con decisión. | S |
| H-04 | P1 | **Rayos MTG-LI** toman como hora del dato la de la consulta: sin productos, el canal sale fresco con 0 descargas. Agravante: los fallos de descarga se tragan en silencio (`:1549-1550`), así que también sale «0 descargas, fresco» si fallan todas. Hoy está inactivo porque no hay clave. | `src/portinatx_degen.py:1530`, `:1552` | La hora del dato debe ser la del último producto. Sin producto, UNKNOWN. | S |
| H-05 | P1 | **WU** usa `obsTimeUtc or now_utc()`: una observación sin hora pasa por fresca. Agravante: si `observations` llega vacío, se añade un punto sin valores fechado «ahora» (`:827-832`). | `src/portinatx_degen.py:827` | Sin hora, el dato se descarta o se marca UNKNOWN. | S |
| H-06 | P1 | **No hay motor de outflows**: ni DCAPE, ni reventón, ni propagación marítima. El frente de racha solo se ve si una estación lo mide. | `grep -i "dcape\|downburst"` en `src/` no da resultados | Aplazarlo (informe D) hasta tener el archivo de radar y el episodio reconstruido. El DCAPE solo como contexto. | L |
| H-07 | P1 | **Inversión de valle**: la inversión observada se calcula, pero no marca los puntos. En el respaldo MET Norway la temperatura usa un gradiente fijo de 6 °C/km; el ajuste de altitud de Open-Meteo no se contrasta con la inversión observada. | `src/pirineo.py:674`, `:298-301`, `:1474` | Marcar los puntos afectados cuando haya inversión. | M |
| H-08 | P1 | El **simulador de innivación** aplica la ficha TR10 y el caudal del escenario a todos los cañones de OSM. Está rotulado como SUPUESTO, pero en la práctica da energía y producción supuestas a cañones sin ficha. Ya existe la separación `muestra_osm`/`flota_declarada` (`:23-26`). | `scripts/geo05_simulador.py:66` | Separar la flota con ficha de la flota UNKNOWN en el resultado. | S |

**Otras carencias reales, según los informes, sin reverificar por mi parte:**

- **Métricas:** faltan BSS, diagrama de fiabilidad e intervalos; el CRPS no corrige el tamaño del ensemble (B).
- **Calidad:** conviven siete vocabularios sin unificar y no hay un cuarto eje visible de calidad (A).
- **Bilingüe:** 26 de 86 documentos tienen versión EN y no hay test de paridad (A).
- **Bosque:** no hay cubierta forestal (C).
- **Tests sin cubrir:** T03 (cumplido por construcción, sin test explícito) y T05 (racha de periodo frente a instantánea) (A, B).

**Umbrales de caducidad (§5.4):** los del código son más laxos que los de la auditoría. Ejemplo: radar 30 min en el código frente a 10 en la auditoría. Ninguno de los dos está calibrado. Recomendación: fijar cada umbral como cadencia más latencia medida, no copiar las cifras de la auditoría (A).

## 3. Afirmaciones de la auditoría que no se sostienen o hay que matizar

- **«Instrucciones.txt»** no existe en el repositorio (`find`, informe D). No se puede verificar contra qué texto se puntuó.
- **Puntuaciones de 0 a 10:** no tienen método. La propia auditoría las declara orientativas, así que no sirven como línea base.
- **Episodio de Portinatx de agosto de 2026:** no hay ningún registro en el repo. Las «rachas de ~100 km/h» son una estimación del usuario: UNKNOWN. No puede sostener por sí solo una prioridad. **Actualización:** AEMET registra 91 km/h del oeste en el aeropuerto de Ibiza el 21-8-2026 (récord diario); ver [01, §4](01-especificacion-v2-contraste.md). Sigue sin haber medida en Portinatx.
- **AIFS:** añadirlo no aporta independencia respecto a IFS. El repo ya lo trata así en Pirineo.
- **Brier:** sin BSS, dice poco en sucesos raros. **Máximo en vecindad:** no es una probabilidad.
- **Calibración en cinco dimensiones** (modelo × localidad × fenómeno × horizonte × régimen): no tiene datos que la sostengan. Choca con `docs/ROADMAP.md:62-63`.
- **«Motor de alertas»** con emisión y cancelación: roza la regla de no sustituir avisos oficiales (`CLAUDE.md` §6, `docs/DECISION-P0.md`). Solo es aceptable el «modo degradado».

## 4. Plan propuesto (lo decide el titular)

| Orden | Trabajo | Quién | Hecho cuando |
|---|---|---|---|
| 0 | Consolidar la captura prospectiva (`nwp-capture.yml` ya corre con éxito desde el 16-12, con alguna ejecución *skipped*), aprovisionar el almacén durable y desbloquear `archive.yml` | **Titular** | 7 días seguidos con ≥2 capturas programadas al día; `archive.yml` en *success*; `forensic_state_durable: true` con evidencia |
| 1 | Arreglar H-01, H-04 y H-05 (los datos ausentes no deben parecer calma ni frescura), con tests | Ingeniería, PR aparte | Los tests nuevos fallan con el código actual y pasan con el arreglo; CI en verde |
| 2 | Arreglar H-02 (ponderación por institución) y H-03, con test T02 | Ingeniería, PR aparte | Lo mismo que en el paso 1 |
| 3 | Contrato de fuente común **sin mover archivos** (paquetes 01 y 02 reducidos) | Ingeniería | Test de esquema sobre las fuentes publicadas; 0 archivos movidos |
| 4 | Primer informe de verificación con ≥30 días de pares reales; BSS y fiabilidad | Estadística | Informe que separa lo retrospectivo de lo prospectivo |
| — | Aplazados con prerrequisito: outflows (05), ensembles espaciales (06), DEM (08), oceanografía (09), manto (11), SEPI (14) y UI unificada (16) | — | Ver informe D, §4 |
| — | Rechazados por ahora: reestructura `meteoregional/`, hidrología (10), nuevo simulador de innivación (12) y 15 agentes en el producto | — | — |

La fase 1 de la auditoría (reescribir las instrucciones como «constitución» de 15 principios) es viable como documento. Según la verificación independiente:

- **Recogidos de forma explícita: unos 8 de los 15** (1, 2, 5, 6, 7, 12, 13 y 15). Están repartidos entre `CLAUDE.md` §6, `docs/DECISION-P0.md` y `docs/ARQUITECTURA-UNIFICADA.md`; solo 4 figuran en los dos primeros.
- **En parte: 3** (10, 11 y 14).
- **No aparecen: 4** (3, impacto ≠ severidad; 4, peligro ≠ riesgo sobre el receptor; 8, resolución nominal ≠ habilidad local; 9, incertidumbre espacial, temporal y física).

Sería más útil un mapa de equivalencias que una reescritura. Los principios 3, 4, 8 y 9 son el contenido nuevo real.

## 5. Límites

- Se trabajó sobre un **resumen** de la auditoría, no sobre su texto original.
- Un `grep` prueba que un concepto aparece, no que sea correcto. No hay ninguna medida de habilidad predictiva: sin pares puntuables, nadie puede tenerla.
- No se verificó el estado actual de Actions, Pages ni Render (sin red). No se ejecutaron los tests de navegador.
- **Verificación final:** un agente `testing-reality-checker` abrió cada cita. Confirmó H-01 a H-06 y H-08, y obligó a corregir el ejemplo de H-01, la precisión de H-07, la cifra de principios del §4 y la redacción del paso 0. Las correcciones están aplicadas.
- **Independencia:** los informes salen de la misma sesión y del mismo modelo. Separar roles no equivale a juzgar de forma independiente. El titular debería contrastar personalmente el bloqueo operativo (§1.2) y H-01.
