# D — Registro de decisión y desafío independiente: propuesta «METEOREGIONAL 2.0»

Fecha: 2026-12-16 · Método: Strategic Assurance Lead (registro de decisión, 7 pruebas de coherencia, 14 patologías) + Strategic Red Team (contradicción crítica, supuesto indispensable, reacción competente, salida).
Alcance de este informe: **la propuesta**, no el código. No se ha hecho inventario de código; las comprobaciones de código citadas son `grep` puntuales para contrastar afirmaciones de carencia concretas, no una auditoría de cobertura.
Fuente de la propuesta: `docs/meteoregional/auditoria-resumen.md` (resumen, no el texto original; ver limitación L-1).
Etiquetas: **OBSERVADO** (comprobado aquí con archivo o comando), **SUPUESTO** (inferencia razonable no comprobada), **UNKNOWN** (no disponible).

> Este documento es un registro de juicio. **No autoriza** ninguna reestructura, publicación, despliegue, activación de proveedores, cambio de pesos ni fusión. Decide el titular.

---

## 1. Registro de decisión

| Campo | Contenido |
|---|---|
| **Decisión** | Qué partes de la auditoría externa «METEOREGIONAL 2.0» se adoptan como trabajo del proyecto, en qué orden y con qué condición de aceptación. |
| **Objeto (lo que se protege)** | Que MeteoPortinatx llegue a poder **demostrar o refutar habilidad predictiva propia** (pronóstico congelado frente a observación) sin degradar las garantías epistémicas que ya cumple (aviso oficial literal, UNKNOWN ≠ 0, dato caducado visible, sin autoridad operativa). |
| **No-objeto (lo que no debe optimizarse en su lugar)** | Número de módulos, de dominios (océano, hidrología, manto), de agentes o de tests; puntuación de la auditoría; parecido estructural con «meteoregional/»; cobertura conceptual. Tampoco es objeto «parecer un servicio regional de avisos». |
| **Resultado mínimo suficiente** | Pares pronóstico-observación puntuables acumulándose de forma programada y durable, con al menos una métrica (p. ej. MAE/Brier/CRPS ya existentes) calculada sobre datos reales; y las garantías actuales intactas en CI. |
| **Horizonte** | 90 días para el primer bloque de validación prospectiva (el propio proyecto lo nombra: `RELEASE_STATUS.json` campo `notes`, «90-day prospective validation have not started»). |
| **Dueño de la decisión** | El titular del proyecto. Agentes y auditor externo proponen; ninguno concede autoridad (`CLAUDE.md` §1, §5). |
| **Restricciones** | `CLAUDE.md` §6 (experimental, no sustituir AEMET/SMA/Météo-France, UNKNOWN no es cero, sin órdenes de evacuación/navegación, sin proveedores de pago sin consentimiento, sin copiar código de terceros); `docs/ROADMAP.md` §3 (líneas 60–65: no cambiar pesos ni activar aprendizaje adaptativo, no declarar habilidad sin verificación independiente, no publicar v0.7); `docs/ESTADO-PROYECTO-2026-12-07.md` «Qué no hacer ahora» (líneas 63–68: no abrir nuevas líneas en sombra/simulación/laboratorio hasta decidir el paso 5); CI con `SHA256SUMS.txt` (`CLAUDE.md` §7). |
| **Hipótesis causal de la propuesta** | Más estructura (contrato común, 15 módulos/agentes, 16 paquetes, nuevos dominios) → más rigor → mejor sistema regional. |
| **Hipótesis causal alternativa (la del proyecto)** | El cuello de botella no es conceptual sino operativo: sin captura durable no hay pares, sin pares no hay verificación, sin verificación cualquier módulo nuevo es otro elemento inerte (E-01, E-04 de `docs/ESTADO-PROYECTO-2026-12-07.md` líneas 15 y 18). |
| **Falsador** | Si se demostrara que la captura y el almacén durable están bloqueados por la arquitectura actual (y no por activación/credenciales del titular), la reestructura ganaría peso. Hoy la evidencia apunta a lo contrario (R-01). |
| **Criterio de parada** | Detener cualquier paquete nuevo de dominio si a los 30 días no hay pares puntuables acumulándose; detener la reestructura si rompe un solo test existente o la integridad. |
| **Reserva** | Tiempo y atención del titular (único con capacidad de activar variables, OAuth, Render): no comprometerla en paquetes P1–P3 mientras siga pendiente el paso 1 del estado del proyecto. |

**Salida estratégica: `REDESIGN`.** El objeto de fondo de la auditoría (rigor, trazabilidad, verificación, «sin dato no es calma») es válido y coincide en buena parte con lo que el proyecto ya declara; los **medios** propuestos (reestructura, 16 paquetes, 15 agentes, nuevos dominios sin datos) no superan las pruebas causal, de conversión y de salida frente al bloqueo real. Ver §4 para lo aceptable con condiciones.

---

## 2. Registro de afirmaciones de la auditoría

### 2.1 Afirmaciones sobre la base de la propia auditoría

| ID | Sev. | Afirmación | Evidencia | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| A-01 | P0 | La auditoría evalúa «Instrucciones.txt» (55 secciones, 1.003 líneas). | `find / -iname "instrucciones*" -not -path "/proc/*"` → sin resultados (ni en el repo ni en el sistema de ficheros de esta sesión). Resumen línea 2. | **OBSERVADO** que el documento no existe aquí; **UNKNOWN** su contenido y su relación con el código. | Tratar la auditoría como revisión de **un documento de especificación**, no del sistema. Ninguna «carencia» puede darse por cierta sin contraste con el código. Pedir al titular el archivo si quiere que se contraste. | S |
| A-02 | P0 | El autor declara no haber inspeccionado código, despliegues, series ni tests. | Resumen línea 2. | **OBSERVADO** (por declaración del propio autor, en el resumen). | Las afirmaciones «falta X» son **hipótesis**, no hallazgos. Ver 2.2: varias ya existen en el código. | S |
| A-03 | P1 | Puntuaciones 0–10 (madurez conceptual 8,5; operativa 4; verificación 3; aprendizaje 2,5; oceanografía/hidrología 3; trazabilidad 4). | Resumen línea 2: sin método, sin rúbrica, sin línea base, sin evaluador independiente. | **OBSERVADO** que no hay método; las cifras son **ESTIMATE** sin procedencia. | No usarlas como métrica ni como objetivo (patología 12, sustitución de métrica). No citarlas en docs del proyecto como medida. Coinciden cualitativamente con lo que el proyecto ya dice de sí mismo (verificación y aprendizaje sin empezar), lo cual no es corroboración independiente. | S |
| A-04 | P1 | Episodio Portinatx agosto 2026: diagnóstico previo de bajo impacto; rachas estimadas ~100 km/h y lluvia muy intensa. | Resumen línea 10. `grep -rniE "agosto" docs --include=*.md \| grep -iE "portinatx\|tormenta\|racha\|episodio"` → sin resultados. | **OBSERVADO** que no está documentado en `docs/`. Las rachas son **relato del usuario** («estimadas»), sin anemómetro citado. Que el motor emitiera «bajo impacto» es **UNKNOWN** (no hay ciclo archivado citado). | Antes de usarlo para justificar un motor de outflows: reconstruir el episodio con datos observacionales (estaciones AEMET, radar, rayos) y el ciclo del motor si existe. Hasta entonces, un solo caso anecdótico no justifica un paquete P1. Etiquetarlo como «aviso comunitario, requiere verificación independiente», como ya hace `src/episode_evidence.py:110`. | M |
| A-05 | P2 | Autor externo con enlaces `utm_source=chatgpt.com`. | Resumen línea 2. | **OBSERVADO** el marcador; **SUPUESTO** que el texto fue generado o asistido por un LLM sin acceso al repo. | No es descalificante, pero refuerza A-01/A-02: tratar todo como propuesta, no como diagnóstico. No tomar las fuentes enlazadas como citas verificadas. | S |
| A-06 | P2 | El brief de este encargo dice «~130 tests». | `ls tests \| wc -l` → 115 entradas (107 `.py`, 7 `.cjs`, 1 fixtures); `grep -rhoE "def test_" tests \| wc -l` → 1002; `docs/ESTADO-PROYECTO-2026-12-07.md:9` → «730 pruebas en verde». `SHA256SUMS.txt` → 794 líneas. | **OBSERVADO** (cifras distintas según qué se cuente). | Al dimensionar el riesgo de reestructura, usar «115 archivos de test, ~1.000 funciones de test Python, 794 entradas en el manifiesto». | S |

### 2.2 Afirmaciones de carencia contrastadas puntualmente (no exhaustivo)

| ID | Sev. | «Falta…» (auditoría) | Evidencia contraria o de apoyo | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| A-10 | P1 | 4.2 No se define independencia de fuentes; AIFS. | `src/pirineo_meta.py:47-48`: «AIFS ENS pertenece a la familia ECMWF… no añade una familia independiente»; `SHADOW_ENSEMBLES` en sombra. `src/forecast_ledger.py:631,687,695` cuentan `n_independent_events`. | **OBSERVADO**: existe agrupación por familia en Pirineo. **UNKNOWN** si cubre proveedor/condiciones de contorno o Portinatx. | No es carencia; como mucho, generalizar el registro de familias (contrato pequeño) y un test T02. | S |
| A-11 | P1 | 8.1 Archivo forense inmutable; 8.2 métricas. | `src/forecast_ledger.py:2` «immutable, auditable forecast/observation pairing»; `:244` «Immutable records on *local* filesystem; not a remotely notarized archive»; CRPS en `:159,213`; Brier en 6 archivos de `src/`. | **OBSERVADO**: el mecanismo existe; lo que falta es **almacén durable y datos** (`RELEASE_STATUS.json`: `forensic_state_durable: false`, «no scorable forecast-observation pairs»). | El paquete 03 de la auditoría ya está construido; el trabajo real es operativo (activar y persistir), no de diseño. | S–M |
| A-12 | P1 | 5.3/5.4 Ausencia ≠ calma; estados de calidad; caducidad por hora de observación. | `docs/DECISION-P0.md:23,24,34` («UNKNOWN no se convierten en 0», «sin dato · no equivale a calma», `issued` obligatorio); `src/portinatx_degen.py:19,76,1023` (OBSERVED/STALE, «un dato viejo es STALE, no 0»); `CLAUDE.md:73`. | **OBSERVADO** el principio y su implementación parcial. Los umbrales concretos de la auditoría (radar ≤10 min, etc.) son **SUPUESTO** sin justificación; el proyecto declara umbrales distintos (60/360 min presentación) y pide calibrarlos con cadencia real (#22). | No adoptar los umbrales de la auditoría por decreto: calibrarlos con la cadencia archivada (issue #22). Los 5 estados de calidad pueden mapearse sobre los existentes sin renombrar. | S |
| A-13 | P2 | 7.1 No usar niveles de presión bajo el terreno; 7.3 bulbo húmedo; 7.2 SWE. | `grep` en `src/`+`scripts/`: «T925\|bajo el terreno\|…» 8 archivos; «bulbo h\|wet.bulb\|Stull» 27; «SWE» 15. | **OBSERVADO** que los términos aparecen; **UNKNOWN** si la lógica es correcta (fuera de alcance; lo cubre el inventario de código). | Verificar con el inventario antes de abrir paquetes 08/11/12. | S |
| A-14 | P1 | 5.2 Motor de outflows (downburst/DCAPE, gust front). | `grep -rilE "downburst\|DCAPE\|outflow" src scripts tests docs` → 0. | **OBSERVADO**: no existe. | Carencia real, pero de alto riesgo científico (R-05). Solo como diagnóstico experimental tras tener pares de racha observada. | L |
| A-15 | P2 | 6.1/6.3 Oceanografía (SOCIB, Copernicus Marine). | SOCIB en 2 archivos de `src/`; Copernicus/CMEMS en 1; PORTUS y radar HF activos (`RELEASE_STATUS.json` `verified_live_data`). | **OBSERVADO** ingesta marina parcial; **UNKNOWN** oleaje/nivel del mar/runup. | No abrir «módulo oceanográfico»; cerrar antes el pareo boya/modelo pendiente (#8, `ESTADO` línea 38 y paso 6). | M |
| A-16 | P2 | 6.2 Hidrología, cuenca, inundación compuesta. | `docs/DECISION-P0.md:25`: observaciones manuales de inundación (`runoff`/`flooding`) no se publican por privacidad. No se buscó modelo hidrológico. | **SUPUESTO**: no hay datos de caudal ni de humedad del suelo integrados. | Rechazar por ahora (R-04). | — |

### 2.3 Afirmaciones que chocan con reglas del proyecto

| ID | Sev. | Elemento de la propuesta | Regla con la que choca | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| A-20 | P0 | 9 «Cuatro ejes» con «aviso institucional» y «peligro local», histéresis de escalada/cancelación; T13 aviso oficial siempre visible. | `CLAUDE.md:73` (no presentar diagnóstico como aviso oficial); `docs/DECISION-P0.md:26` («no sustituye protección civil / AEMET… nunca se presenta como monitorización permanente ni como alerta push»). Un «motor de alertas» con «cancelación» y «reactivación» imita el ciclo de vida de un aviso. `RELEASE_STATUS.json` `notes`: «Do not imply uninterrupted weather surveillance». | **OBSERVADO** el choque de vocabulario; **SUPUESTO** el riesgo de confusión en usuarios (sin pruebas con usuarios: issue #11, 0 sesiones). | Aceptar solo el eje «calidad observacional» y el estado «desconocido ≠ bajo» (ya existentes). Renombrar «motor de alertas» → «nivel interno de seguimiento» y prohibir «cancelación/emisión» en la interfaz. T13 ya es regla: añadirlo como test si no existe. | S |
| A-21 | P0 | 8.3 Calibración modelo×localidad×fenómeno×horizonte×régimen; 5.1 pesos por horizonte; T15. | `docs/ROADMAP.md:62-63` («no se hará sin decisión expresa: cambiar los pesos operacionales o activar el aprendizaje adaptativo… declarar habilidad sin verificación independiente»). | **OBSERVADO** | Compatible solo como cálculo **en sombra** con decisión expresa; T15 es coherente con la regla y puede adoptarse ya. Con 0 pares, una calibración de 5 dimensiones sobreajusta (R-03). | S (T15) / L (calibración) |
| A-22 | P1 | 10 Estructura «meteoregional/» y 16 paquetes, varios en laboratorio/sombra. | `docs/ESTADO-PROYECTO-2026-12-07.md:65` («No abrir nuevas líneas en sombra, simulación o laboratorio hasta decidir el paso 5»); `docs/DECISION-P0.md:17` («no se reescriben unas 60 secciones del motor original»). | **OBSERVADO** | Rechazar la reestructura (R-02). Si se quiere el contrato común, documentarlo sobre los módulos actuales. | — |
| A-23 | P1 | 7.4 Índice de condiciones de esquí; 7.3 simulador de innivación. | `docs/DECISION-P0.md:14` («sin certificar pistas, carreteras o aludes»); `CLAUDE.md:73` (no sustituir SMA/Météo-France). La propia auditoría dice «sin inventar rendimiento de cañones» y remite a boletines oficiales. | **OBSERVADO** compatible si conserva componentes y no da veredicto. | Aplazar; el agente `parte-esqui-pirineo` ya cubre el parte. No crear un índice agregado sin usuarios. | M |
| A-24 | P2 | 6.3 Fuentes SOCIB, Copernicus Marine, EMODnet, Meteoclimatic, IGN, IDEIB. | `CLAUDE.md:74` (no activar proveedores de pago sin consentimiento); `docs/ROADMAP.md:65` (no usar redes privadas sin permiso y atribución); Meteoclimatic es red de aficionados. | **UNKNOWN** licencias y cuotas de cada una. | Revisión de licencias (`support-legal-compliance-checker`) antes de cualquier conector. | M |
| A-25 | P2 | 16 UI/UX unificada y documentación bilingüe (T16 paridad ES/EN). | `CLAUDE.md:76` (español en interfaz); ya existen `README.en.md`, `DECISION-P0.en.md`. | **OBSERVADO** que hay bilingüismo parcial. | No prioritario; la revisión UX está en `docs/ux-review/` con G0 «NEEDS WORK» pendiente del titular (`ESTADO` línea 46). | — |

---

## 3. Red team

```yaml
strategy_restated: >
  Convertir MeteoPortinatx en una plataforma regional multi-dominio (atmósfera, océano,
  hidrología, manto) reestructurada en «meteoregional/», con 16 paquetes, 15 agentes,
  15 principios y 16 tests, partiendo de una especificación que no es el código.
critical_contradiction: >
  La propuesta pone «verificación y calibración» (07) en P1 y dominios nuevos en P1–P2,
  pero el proyecto aún no tiene UN solo par pronóstico-observación puntuable. Todo
  módulo nuevo produce salidas que no se pueden verificar, es decir, aumenta exactamente
  la deuda que la auditoría critica (verificación 3/10, aprendizaje 2,5/10).
indispensable_assumption: >
  Que el obstáculo es de diseño/arquitectura. La evidencia del repo dice que es de
  activación y almacenamiento (variables de Actions, almacén durable, archive.yml skipped,
  Render sin redesplegar), y que esas palancas las tiene solo el titular.
why_it_matters_to_superior_purpose: >
  Sin pares, el proyecto no puede ni demostrar ni refutar habilidad; cada día sin captura
  durable es un día perdido que no se recupera (ESTADO E-01).
alternative_explanation: >
  Las «carencias» detectadas pueden ser carencias del documento Instrucciones.txt, no del
  sistema: varias (independencia por familias, ledger inmutable, CRPS, STALE≠0) ya están
  implementadas.
competent_reaction: >
  CI y manifiesto: una reestructura masiva rompe rutas en 794 entradas de SHA256SUMS y
  ~115 archivos de test; los workflows programados apuntan a rutas actuales. Usuarios:
  sin pruebas (0 sesiones), un vocabulario de «alertas» puede leerse como aviso oficial.
resource_conversion_failure: >
  15 agentes y 16 paquetes no convierten en datos observados; la cuota de agentes y host
  ya aparece como bloqueo (ROADMAP B6, «Cuota de agentes y host»). Hidrología y manto no
  tienen series observadas con las que calibrar.
legitimacy_or_admissibility_issue: >
  Motor de alertas con emisión/cancelación roza la regla de no sustituir avisos oficiales.
  Nuevas fuentes sin revisión de licencias.
epistemic_gap: >
  Documento evaluado ausente; episodio de agosto sin datos; puntuaciones sin método;
  umbrales de caducidad sin justificación.
transition_or_exit_gap: >
  No hay criterio de parada ni de retirada por paquete; repite el patrón de elementos
  inertes sin fecha (ESTADO E-04).
classification: fatal_defect   # para la reestructura y la expansión de dominios tal cual
recommended_action: redesign   # aceptar un subconjunto pequeño, condicionado; ver §4
minimum_evidence_needed: >
  (1) 7 días seguidos con ≥2 capturas programadas al día en almacén durable;
  (2) bias.n > 0 en pares radar–pluviómetro; (3) un episodio reconstruido con datos.
what_would_change_our_mind: >
  Que la arquitectura actual impida técnicamente la captura durable o el pareo, o que el
  titular, informado, acepte explícitamente el riesgo de dispersión.
residual_risk_owner: titular
```

### Hallazgos de red team

| ID | Sev. | Riesgo | Evidencia | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| R-01 | P0 | **Competir con el bloqueo real.** El único trabajo que desbloquea «aprender» es activar captura + almacén durable + archivo de radar; depende del titular, no de diseño. Cualquier paquete que consuma su atención antes lo retrasa (patología 1, inversión de nivel; 5, dispersión). | `RELEASE_STATUS.json` `notes`: «durable private store is not provisioned and archive.yml (radar frames) is still skipped… no scorable forecast-observation pairs: calibration and 90-day prospective validation have not started»; `forensic_state_durable: false`; `docs/ESTADO-PROYECTO-2026-12-07.md:54` (paso 1, esfuerzo S, decide el dueño). | **OBSERVADO** | Paso 0 de cualquier plan: cerrar el paso 1 del estado del proyecto con su criterio («7 días seguidos con ≥2 capturas programadas al día y auditoría F0 sin aviso de inactividad») + activar `archive.yml`. | S (técnico) — depende del titular |
| R-02 | P0 | **Reestructura «meteoregional/» = reescritura de alto coste y nulo valor medible.** Mover módulos rompe imports, rutas de workflows, tests y manifiesto; el `.pyz` y las rutas de Pages/Render dependen de la estructura. No produce un solo dato nuevo. Riesgo de regresión silenciosa en garantías hoy testadas. | 49 archivos en `src/`, 115 en `tests/`, 794 líneas en `SHA256SUMS.txt`, 20+ workflows en `.github/workflows/`; `docs/DECISION-P0.md:17,47`. | **OBSERVADO** el tamaño; **SUPUESTO** el coste exacto. | **Rechazar.** Alternativa: un documento de arquitectura lógica que mapee las capas de la auditoría (ingesta, QC, dominios, verificación) a los módulos **existentes**, más contratos y tests en los puntos de unión. Cero movimientos de archivos. | — / S (alternativa) |
| R-03 | P0 | **Calibración prematura.** 8.3 con 5 dimensiones sobre 0 pares → sobreajuste o calibración vacía presentada como «probabilidad calibrada» (choca con la distinción que la propia auditoría pide en 4.4). | `RELEASE_STATUS.json` `scientific_skill_calibrated: false`; `docs/ROADMAP.md:62-63`. | **OBSERVADO** | Aplazar hasta N mínimo de pares por celda definido por `academic-statistician`; empezar por 1 dimensión (modelo×horizonte) en sombra. | L |
| R-04 | P1 | **Dispersión de alcance** a hidrología, oceanografía extendida, manto nivoso, simulador de innivación, SEPI: dominios sin series observadas propias ni permisos, que reproducen el patrón de «13 módulos inertes». | `docs/ESTADO-PROYECTO-2026-12-07.md:18` (E-04), `:65`; `docs/ROADMAP.md` B4 (conectores Davis inertes, «Cooperación de CYNP y MeteoCadí»). | **OBSERVADO** el patrón; **SUPUESTO** que se repetiría. | Rechazar 10, 12, 14 ahora; aplazar 09 y 11 a que haya pares en el dominio atmosférico. Regla: ningún dominio nuevo sin fuente observacional con permiso y criterio de retirada fechado. | — |
| R-05 | P1 | **Motor de outflows sobre un anecdotario.** Downburst/gust front a escala local es un problema de nowcasting difícil; sin radar archivado ni rachas observadas pareadas, no puede verificarse; un falso negativo publicado erosiona la confianza más que no tenerlo. | A-04, A-14; issue #10 (advección/ETA) necesita archivo de radar (`ESTADO` línea 39). | **OBSERVADO** ausencia de datos; **SUPUESTO** riesgo reputacional. | Aplazar. Primero: reconstrucción forense del episodio de agosto con datos (si existen) y benchmark de advección frente a persistencia (#10). | L |
| R-06 | P1 | **15 agentes / constitución de 15 principios.** Añade gobernanza sin capacidad medida; el toolkit Ante ya declara su planificador no validado (`CLAUDE.md` §5.5); la cuota de agentes ya es un bloqueo. Riesgo de teatro de revisión (RED TEAM THEATRE RISK). | `CLAUDE.md` §5 punto 5; `docs/ROADMAP.md` (B6 «Cuota de agentes (2-12) y host»; paquetes de evidencias «preparados, sin ejecutar»). | **OBSERVADO** | Rechazar como componentes del sistema. El «CONTRARIAN obligatorio en severos» ya existe como práctica (`strategic-red-team`). Los 15 principios: contrastar con `CLAUDE.md` §6 y añadir solo los que falten, en una línea cada uno. | — / S |
| R-07 | P1 | **Vocabulario de alerta** (escalada, cancelación, reactivación) puede leerse como aviso oficial. | A-20. | **SUPUESTO** (sin pruebas con usuarios). | Ver A-20. | S |
| R-08 | P2 | **Umbrales de caducidad decretados** (radar ≤10 min…) más estrictos que la cadencia real de algunas fuentes marcarían como caducado casi todo (HF ya estaba a 241 min con límite 90). | `RELEASE_STATUS.json` `verified_live_data` (HF STALE, 241 min). | **OBSERVADO** el dato; **SUPUESTO** el efecto. | Calibrar con cadencia archivada (#22). | S |
| R-09 | P2 | **Escalada de compromiso futura.** Un roadmap de 16 paquetes sin criterios de parada genera inercia; el proyecto ya fusionó >100 PRs en 25 días con casi todo sin activar. | `docs/ESTADO-PROYECTO-2026-12-07.md:9`. | **OBSERVADO** | Cada paquete aceptado lleva fecha de activación o retirada (paso 5 del estado). | S |

### Pruebas de coherencia (no puntuadas)

| Prueba | Resultado | Defecto |
|---|---|---|
| 1 Propósito | Falla para la reestructura y los dominios nuevos: sirven a «cobertura», no a «demostrar habilidad». | FATAL_DEFECT (reestructura) |
| 2 Causal | Falla: no hay mecanismo de «más módulos» → «pares puntuables». | FATAL_DEFECT |
| 3 Interactiva | Parcial: no modela CI/manifiesto, workflows ni lectura de usuarios. | PENDING_EVIDENCE (usuarios, #11) |
| 4 Conversión | Falla: agentes y paquetes no convierten en datos; la palanca es del titular. | FATAL_DEFECT |
| 5 Legitimidad | Riesgo en «motor de alertas» y fuentes sin licencia. | ACCEPTED_RISK solo si se aplica A-20/A-24 |
| 6 Epistémica | Falla: documento ausente, episodio no documentado, puntuaciones sin método. | PENDING_EVIDENCE |
| 7 Salida | Falla: sin criterios de parada por paquete. | FATAL_DEFECT (corregible exigiendo fechas) |

Patologías presentes: 1 inversión de nivel, 5 dispersión, 6 plan sin fricción (asume datos que no existen), 7 velocidad desorientada, 12 sustitución de métrica (puntuaciones), riesgo de 13 (escalada) si se aprueba entero.

**Lo mínimo con más valor:** activar captura + almacén durable + archivo de radar (titular), y en paralelo una sola pieza de código acotada: los tests de regresión de la auditoría que expresan **reglas ya vigentes** (T01, T02, T05, T06, T11, T12, T13, T14, T15) donde no existan. Valor alto, riesgo bajo, sin abrir dominios.

**Alternativa a la reestructura:** «arquitectura por contrato, no por carpetas»: un mapa (1 documento) de las capas de la auditoría sobre los módulos actuales + esquema común de metadatos de fuente (origen, familia, hora de observación, estado de calidad) validado por tests en los puntos de unión. Cero `git mv`.

---

## 4. Recomendación por paquete (la decide el titular)

| Paquete | Decisión | Condición de aceptación medible |
|---|---|---|
| **Paso 0 (no está en la auditoría)**: captura prospectiva + almacén durable + `archive.yml` | **ACEPTAR, prioridad absoluta** | 7 días seguidos con ≥2 capturas programadas/día en almacén durable; `archive.yml` con ejecuciones `success` (no `skipped`); `forensic_state_durable: true` en `RELEASE_STATUS.json` con evidencia. |
| 01 Contrato común de datos y trazabilidad | **ACEPTAR reducido** (sin reestructura) | Documento de esquema + test que valide que cada fuente publicada trae origen, familia, hora de observación (no de descarga) y estado de calidad; 0 archivos movidos; CI, integridad y selftest en verde. |
| 02 Calidad y caducidad de fuentes | **ACEPTAR reducido** | Mapear los 5 estados a los existentes (OBSERVED/STALE/UNKNOWN…); umbrales derivados de la cadencia archivada (#22) con su fuente, no los de la auditoría; test T01 y T12 en verde. |
| 03 Archivo inmutable | **YA EXISTE** (`src/forecast_ledger.py`); aceptar solo la parte operativa | = Paso 0 + test T14 (registro histórico no modificable) si no existe. |
| 04 Motor de alertas y modo degradado | **ACEPTAR solo «modo degradado»; RECHAZAR «motor de alertas»** | T01 (radar caído → degradado, nunca despejado) y T13 en verde; 0 apariciones en la interfaz de «emitir/cancelar aviso» o equivalentes (grep en `src/*.html`/`*.js`). |
| 07 Verificación y calibración | **ACEPTAR verificación; APLAZAR calibración** | Verificación: primer informe con MAE/Brier/CRPS sobre ≥30 días de pares reales, separando retrospectivo/prospectivo. Calibración: solo tras N mínimo por celda fijado por `academic-statistician`, en sombra, con decisión expresa (`ROADMAP.md:62`). |
| 06 Ensembles y probabilidades espaciales | **APLAZAR** | Reabrir cuando 07 tenga ≥30 días; condición: la UI nunca llama «probabilidad» a una fracción ensemble (ya regla, `DECISION-P0.md:15`). Registro de familias (T02) se puede aceptar ya (S). |
| 05 Nowcasting por objetos y outflows | **APLAZAR** | Prerrequisitos: archivo de radar ≥30 días, benchmark #10 frente a persistencia, y el episodio de agosto reconstruido con datos observados (o descartado por falta de ellos). |
| 08 DEM, exposición y microclimas | **APLAZAR / verificar existente** | Inventario de código confirma qué hay (`pirineo_orografia.*`, `relieve_prevision.py`); Render redesplegado con `orografia` (paso 3 del estado). |
| 09 Oceanografía y batimetría | **APLAZAR** | Antes: un caso `PAIRED` boya/modelo publicado (#8). Licencias de SOCIB/Copernicus revisadas. |
| 10 Hidrología e inundación compuesta | **RECHAZAR ahora** | Reconsiderar solo con fuente de caudal/humedad con permiso y un caso de validación; nunca con datos privados de inundación (`DECISION-P0.md:25`). |
| 11 Manto nivoso | **APLAZAR** | Datos de nieve observada con permiso (CYNP/MeteoCadí, `ROADMAP` B4) y QC de temporada ejecutado. |
| 12 Simulador de innivación | **RECHAZAR ahora** | Ya existe laboratorio sin publicar (`ROADMAP` Fase C); no abrir otro hasta decidir activación o retirada (paso 5). |
| 13 Reconstrucción forense | **ACEPTAR acotado a 1 episodio** | Un episodio (p. ej. 17–20 oct 2026, si hay ciclos archivados) reconstruido con datos y procedencia; si no hay ciclo archivado, documentarlo como UNKNOWN. |
| 14 Integración SEPI | **APLAZAR** | Ya hay verificación SEPI (#134, `ROADMAP` línea 3); no ampliar. |
| 15 Agentes y revisión adversarial | **RECHAZAR como sistema**; mantener como práctica | Seguir `CLAUDE.md` §4–5; sin 15 agentes en producto. |
| 16 UI/UX unificada y bilingüe | **APLAZAR** | Cerrar G0 de `docs/ux-review/` y obtener ≥5 sesiones reales (#11). |
| 10 (arquitectura) «meteoregional/» | **RECHAZAR** | Sustituir por mapa de capas sobre módulos actuales (S). |
| Tests T01–T16 | **ACEPTAR** los que codifican reglas vigentes (T01, T02, T05, T06, T11, T12, T13, T14, T15) si no existen; **APLAZAR** T03, T04, T07–T10, T16 a sus paquetes | Cada test nuevo falla en una mutación deliberada del código (prueba de que muerde) y pasa en `main`; manifiesto regenerado; ningún test existente desactivado. |

---

## 5. Límites y no cubierto

- **L-1** Se trabajó sobre un **resumen** de la auditoría, no sobre el texto original; matices pueden haberse perdido. UNKNOWN.
- **L-2** Las comprobaciones de código son `grep` de términos: prueban presencia de un concepto, no su corrección ni su cobertura. El inventario lo hacen otros agentes; si contradice A-10…A-15, prevalece el inventario y debe decirse.
- **L-3** No se verificó el estado actual de Actions, Pages ni Render (sin red). Las cifras operativas proceden de `RELEASE_STATUS.json` (reverificado parcialmente el 2026-12-16 solo en conclusiones de Actions).
- **L-4** No se dispone de `Instrucciones.txt`, ni de datos del episodio de agosto 2026, ni de pruebas con usuarios.
- **L-5** Independencia: este informe y el de los inventariadores salen de la misma sesión y del mismo modelo; separación de roles no es independencia de juicio. Riesgo de teatro de revisión moderado; mitigación: el titular contrasta R-01 y R-02 personalmente (abrir `RELEASE_STATUS.json` y el estado del 7-12).
