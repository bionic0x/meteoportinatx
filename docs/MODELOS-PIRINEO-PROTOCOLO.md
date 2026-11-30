# MODELOS-PIRINEO — Auditoría del uso de modelos y protocolo de selección multimodelo

**Estado (v0.2, 30-11-2026):** protocolo de verificación **pre-registrado, sin congelar**. No hay selector ni pesos nuevos en producción y **no se modifican los pesos operacionales**.
- **D-M1 y D-M3 aplicadas en sombra** el 30-11 (`NWP-SOMBRA.md`): AIFS ENS dentro de la familia ECMWF y ledger prospectivo del Pirineo, sin cambiar lo publicado.
- **Nuevo en v0.2:** observaciones OBS-NET (§6.1, §6.8), verificación específica de las **ventanas de innivación artificial** (§6.9), separación explícita de las clases de resultado (§6.10) y familias candidatas medidas (§4).
- Sin verificación independiente Ante/NEXUS hasta el 2-12-2026 (cuota agotada); quien escribió este documento no lo ha verificado.

**Origen:** informe «Qué modelos funcionan mejor en el Pirineo oriental y cómo debería cambiar MeteoPortinatx» (29-11-2026). Este documento contrasta sus recomendaciones con el código de `main` y convierte las que proceden en un protocolo medible.

Etiquetas: **OBSERVADO** (leído en el código o en una fuente citada), **SUPUESTO** (hipótesis de trabajo), **UNKNOWN** (no comprobado; no es cero).

---

## 1. Diagnóstico ejecutivo

1. **La premisa «el motor se apoya en GFS» no se sostiene para el horizonte 0–72 h.** `src/pirineo.py:118` usa AROME-France HD, ICON-EU e IFS; GFS no participa. (OBSERVADO)
2. **Pero sí existe un problema real más allá de 120 h.** En el ensemble de 15 días (`src/pirineo_meta.py:40`), la familia DWD (ICON-EU-EPS) solo llega a 5 días. A partir del día 6 la combinación por familias se queda con ECMWF y NCEP, y la renormalización de `blend` (`pirineo_meta.py:300`) da **un 50 % a GEFS**. Hoy, en el medio plazo, GFS no está degradado: pesa lo mismo que IFS ENS. (OBSERVADO en el código; la duración de ICON-EU-EPS la publica Open-Meteo.)
3. **La habilidad se mide sin separar el horizonte.** `score_replay` (`pirineo_meta.py:343–351`) agrega todos los plazos entre 24 h y 15 días en un único Brier por familia. Un peso aprendido así no puede ser específico del horizonte. (OBSERVADO)
4. **Las salvaguardas que pide el informe ya existen en parte:**
   - pesos iguales por institución y no por miembro;
   - pesos de habilidad solo con ≥30 días válidos fuera de muestra;
   - tope de dominio del 65 %;
   - una familia ausente nunca cuenta como un voto de «cero nieve».

   Lo que falta es lo dependiente del horizonte, la verificación prospectiva en el Pirineo y la puntuación de las ventanas de producción de nieve por bulbo húmedo.
5. **El pronóstico de 10 días del 30-11 al 9-12 que se apoyaba en GFS determinista** no sale de `pirineo_meta.py`: allí el determinista es solo de comparación (`DETERMINISTIC`, `pirineo_meta.py:46`). Que fuese un producto elaborado en el chat y no del motor es SUPUESTO; no consta en el repositorio.

## 2. Qué usa hoy el motor (OBSERVADO)

| Capa | Archivo | Modelos | Notas |
|---|---|---|---|
| Puntos 0–72 h | `src/pirineo.py:118`, `:264` | `meteofrance_arome_france_hd`, `icon_eu`, `ecmwf_ifs` | Solo variables de superficie (`HV`), así que la falta de niveles de presión en IFS 9 km no afecta a esta capa |
| Perfiles verticales | `src/pirineo.py:362` | `meteofrance_arpege_europe` | Niveles `LEVELS = (925, 850, 700, 600, 500)` (`:122`) |
| Respaldo | `src/pirineo.py:12`, `:139` | MET Norway | Gradiente fijo de 6 °C/km, que no ve las inversiones; se declara en la interfaz |
| Ensemble 15 días | `src/pirineo_meta.py:40` | IFS ENS 0,25° (ecmwf), GEFS *seamless* (ncep), ICON-EU-EPS (dwd) | Pesos iguales por familia; la ausencia no es cero |
| Determinista 15 días | `src/pirineo_meta.py:46` | IFS, GFS, ICON-EU, AROME HD, AIFS *single* | Solo comparación; no entra en la fusión |
| Habilidad | `src/pirineo_meta.py:255–275`, `:343` | Brier fuera de muestra por familia | ≥30 días válidos; tope del 65 %; sin franjas de horizonte |
| Fase de la nieve | `src/knowledge_base.py:39` | Umbral de Tw de 0,7 °C, en estado HYPOTHESIS | No está calibrado localmente |
| Ledger | `src/forecast_ledger.py`, `src/ledger_shadow.py` | Portinatx: congela precipitación y oleaje a 1–6 h | En el Pirineo solo registra observaciones de Météo-France (`pirineo.py:1251`); **no congela pronósticos** |

**Pesos efectivos por horizonte en el ensemble de 15 días.** Son los de hoy, sin habilidad verificada:

| Plazo | ECMWF (IFS ENS) | NCEP (GEFS) | DWD (ICON-EU-EPS) |
|---|---|---|---|
| Días 1–5 | 1/3 | 1/3 | 1/3 |
| Días 6–15 | 1/2 | 1/2 | — (sin datos, no es cero) |

Según la documentación de Open-Meteo (Ensemble API), ICON-EU-EPS tiene 40 miembros y 5 días de horizonte, y GFS Ensemble 0,25°, 31 miembros y 10 días. El alias `ncep_gefs_seamless` combina resoluciones para llegar más lejos; su composición exacta por plazo es UNKNOWN y debe registrarse en el registro de modelos (§5.1).

## 3. Brechas frente al informe

| ID | Recomendación del informe | Estado en `main` | Sev. | Propuesta | Esf. |
|---|---|---|---|---|---|
| M-01 | Degradar GFS | 0–72 h sin GFS. Días 6–15: GEFS al 50 % | P1 | Añadir AIFS ENS como **miembro de la familia ECMWF**, no como familia nueva (la independencia institucional no cambia), y una familia más para días 6–15 si existe acceso (§4). Decisión D-M1 | S |
| M-02 | Núcleo IFS ENS + AIFS ENS a 5–10 días | Solo IFS ENS | P1 | Ídem M-01. AIFS ENS existe desde julio de 2025, lo que limita cualquier retrospectiva | S |
| M-03 | AROME, HARMONIE-AEMET y WRF-Meteocat a 6–48 h | Solo AROME HD; ICON-EU como segundo | P2 | HARMONIE-AEMET y WRF-Meteocat: acceso numérico UNKNOWN (§4). No se integra nada sin acceso verificado y licencia | M |
| M-04 | 0–6 h: observación + nowcast + AROME-PI | Observación sí; AROME-PI no | P2 | Inventariar AROME-PI en Open-Meteo (UNKNOWN). Fuera del alcance de este documento | M |
| M-05 | `forecast_model_registry` | No existe | P1 | §5.1, como dato declarativo versionado | S |
| M-06 | `verification_store` | `forecast_ledger.py` existe, pero no congela pronósticos del Pirineo | P0 para el piloto | Reutilizar el ledger (no crear un segundo almacén). Congelación en sombra vía el archivo de #91; D-M3 | M |
| M-07 | `model_selector` por horizonte y variable | No existe | P2 | Solo tras superar las compuertas (§6.6). Hasta entonces, el selector es una tabla de diseño | L |
| M-08 | Ventanas de producción de nieve por Tw ≤ −2/−4/−6 °C | No existen | P1 | §6.2, como variable de verificación, no como producto | S |
| M-09 | Franjas de plazo | Brier agregado de 24 h a 15 días | P1 | §6.3 | S |
| M-10 | Estratos por régimen | No existen | P2 | §6.4. **GEO-07 no se usa como validado** | M |
| M-11 | Pesos fuera de muestra, contraídos hacia el uniforme | Inverso del Brier y tope del 65 %, sin contracción gradual | P2 | §6.5 | S |
| M-12 | Respaldo explícito que nunca sustituya por GFS en silencio | La ausencia no es cero (sí); no hay sustitución (sí); renormalización sin aviso de qué familias quedan | P2 | Exponer `families` y `effective_weights` por día en la interfaz (ya están en el JSON: `pirineo_meta.py:309–318`) | S |

## 4. Inventario de acceso

| Sistema | Vía | Estado | Comentario |
|---|---|---|---|
| IFS ENS 0,25° | Open-Meteo Ensemble | OBSERVADO en el código | 51 miembros, 15 días, cada 6 h (Open-Meteo) |
| AIFS ENS | ECMWF open data; Open-Meteo Ensemble | Su existencia está OBSERVADA; la clave del modelo en Open-Meteo es UNKNOWN | Según ECMWF, salidas 6-horarias hasta 15 días, cuatro veces al día; AIFS Ensemble archivado desde julio de 2025 |
| ICON-EU-EPS | Open-Meteo | OBSERVADO | Solo 5 días |
| GEFS | Open-Meteo | OBSERVADO | Se conserva como diversidad, no como núcleo |
| PEARP (Météo-France) | Open-Meteo u otra vía | UNKNOWN | No aparece en la API de ensembles de Open-Meteo |
| **MOGREPS-G** (UKMO) | Open-Meteo Ensemble (`ukmo_global_ensemble_20km`) | **OBSERVADO el 30-11-2026** | 18 miembros con T, Td, precipitación y nieve; hasta unos 10 días |
| **Ensemble global de CMC** (Canadá) | Open-Meteo Ensemble (`gem_global_ensemble`) | **OBSERVADO el 30-11-2026** | 21 miembros con las mismas variables; hasta unos 16 días. **Candidata natural a tercera familia en los días 6–15** (D-M2) |
| AROME HD | Open-Meteo | OBSERVADO | |
| IFS HRES 9 km | Open-Meteo ECMWF API | OBSERVADO | Sin niveles de presión: los perfiles siguen viniendo de ARPEGE |
| HARMONIE-AROME AEMET | AEMET OpenData | UNKNOWN | Open-Meteo solo ofrece HARMONIE de KNMI y DMI, cuyos dominios no cubren el Pirineo |
| WRF Meteocat | — | UNKNOWN | No se encontró acceso numérico público |
| AROME-PI | — | UNKNOWN | |

Nada de esta tabla autoriza a activar proveedores de pago ni a aceptar licencias en nombre del titular.

## 5. Arquitectura propuesta (sin tocar el motor)

### 5.1 Registro de modelos (`docs/datos/modelos/registro.json`, futuro)

Es un dato declarativo, no código del motor. Cada entrada contiene:

- `model_key` y `family` (institución);
- `access` (proveedor y clave);
- `horizon_h` y `step_h`;
- `members` y `resolution_km`;
- `variables` (superficie y niveles);
- `first_available` (fecha de inicio del archivo, que limita la retrospectiva);
- `licence`;
- `status`: `ACTIVO`, `CANDIDATO`, `UNKNOWN` o `RETIRADO`;
- `source_ref`: la cita de la documentación del proveedor.

La horquilla de horizonte se declara, no se infiere de la respuesta.

### 5.2 Almacén de verificación

Se reutiliza `src/forecast_ledger.py`: el par congelado antes de la ventana con `captured_at < valid_from`, la regla HINDCAST y la exclusión de observaciones con QC desconocido ya cumplen lo que pide el informe. El piloto necesita **congelar pronósticos del Pirineo**, cosa que hoy no ocurre. Hay dos opciones, y el titular decide (D-M3):

- **(a) Diferida, sin tocar `src/`:** el archivo de #91 guarda cada 6 h el `extended.json`, con familias y deterministas. Un script fuera del motor (`scripts/`) importa después esos ficheros al ledger. Limitación: la hora de captura la fija el manifiesto encadenado del archivo, no una escritura atómica en el ledger. Hay que declarar el nivel de evidencia como «congelado por archivo» y no como PROSPECTIVE del ledger, salvo que la regla de `captured_at` se cumpla con la marca del manifiesto.
- **(b) En sombra dentro del ciclo:** extender `ledger_shadow` al Pirineo, como ya ocurre con Portinatx. Toca `src/pirineo.py` (una llamada opcional bajo `METEO_LEDGER`), así que requiere una autorización expresa del titular, aunque no altere el diagnóstico.

### 5.3 Selector

No se implementa. Su especificación es una función pura `(variable, plazo, régimen, familias disponibles, registro de habilidad) → pesos + estado`. Contrato:

- Sin habilidad que supere las compuertas, devuelve pesos iguales por familia (el comportamiento actual).
- Nunca introduce una familia que no esté presente.
- Siempre devuelve `families_used`, `families_missing` y `fallback_reason`.
- Una ausencia produce el estado `single-family` o `unknown`, nunca una sustitución.

## 6. Protocolo de verificación pre-registrado

Se congela **antes** de ver ningún par. Cualquier cambio posterior lleva fecha, motivo y nueva versión del protocolo, y los resultados anteriores no se reinterpretan.

### 6.1 Unidades de verificación

- **Sitios:** estaciones con serie horaria y QC conocido, más los puntos de `STATIONS` de `pirineo_meta.py:28` **solo** donde haya una estación a ≤3 km y ≤150 m de desnivel. El radio de 3 km es el del ledger; el desnivel es el de D-M4, con sensibilidad a 50 y 100 m.
- **Clases de observación** (detalle en §6.8 y `OBS-NET.md`):
  - **A, red oficial:** XEMA, Météo-France, AEMET y SMA, con su propio control de calidad.
  - **B, red privada con metadatos y control de calidad propio aprobados:** CYNP, MeteoCadí u otras, **solo con permiso del operador**.
  - **C, red privada sin metadatos o sin permiso:** no se usa.
  - La calidad se juzga **estación por estación**, no por ser oficial o privada.
- **Independencia:** la unidad es el día UTC × sitio. Los días consecutivos del mismo episodio no son episodios independientes, así que los intervalos se calculan con *bootstrap* por bloques de episodio.
- **Ausencia ≠ 0:** un día sin observación válida no se puntúa.

### 6.2 Variables y eventos

| Variable | Tipo | Métrica |
|---|---|---|
| T2m horaria | Continua | MAE y sesgo; CRPS para los ensembles |
| Tw horaria (con la presión de la estación) | Continua | MAE y sesgo; CRPS |
| Ventana de producción de nieve | Binaria por día: ≥ *N* h consecutivas con Tw ≤ −2, ≤ −4 y ≤ −6 °C | POD, FAR y CSI (deterministas); Brier con descomposición y diagrama de fiabilidad (fracción de miembros, **cruda y sin calibrar**) |
| Precipitación diaria ≥ 1 / 5 / 10 mm | Binaria | POD, FAR y Brier |
| Nieve ≥ 5 cm/día | Binaria | Brier contra la observación de altura de nieve, solo donde exista un sensor con QC |

Los umbrales −2, −4 y −6 °C vienen del informe; no están calibrados para la nieve producida en Cerdanya ni en Andorra. *N* lo decide el titular (D-M5); la propuesta es 4 h. Es una **verificación de una condición atmosférica**, no de la nieve producida: no se convierte nieve producida en natural.

Las ventanas de producción de nieve tienen su definición completa en §6.9.

### 6.3 Franjas de plazo

0–6, 6–24, 24–48, 48–72, 72–120, 120–168 y 168–240 h, con 240–360 h solo de forma descriptiva. Cada franja se evalúa por separado: no se presta habilidad de una franja a otra.

### 6.4 Estratos por régimen

Estratos definidos **a priori** con la dirección del flujo a 700 hPa del análisis del modelo de referencia (IFS) sobre la caja de la Cerdanya:
- **v0.2, propuesta del titular del 30-11 (D-M6):** **ocho sectores de 45°** (N, NE, E, SE, S, SO, O, NO), más «débil / indefinido» si la velocidad es inferior a 5 m/s;
- como sensibilidad se conserva la agrupación de v0.1 en cuatro (N/NO, S/SO, E/SE y O). Los estratos solo se informan cuando cada uno tiene ≥30 días válidos; si no, se fusionan y se declara. **GEO-07 no se usa como clasificador validado**: el protocolo v0.3 sigue sin congelar.

### 6.5 Pesos

- Solo fuera de muestra: se entrena con la temporada *t* y se aplica a la *t*+1, o con validación cruzada por bloques de episodio dentro de una temporada, declarada.
- Contracción hacia el uniforme: `w = λ·w_habilidad + (1 − λ)·uniforme`, con `λ = n / (n + n₀)`. *n* son los días válidos de la franja y *n₀* = 60 es una propuesta, pendiente de D-M7. Se mantiene el tope del 65 %.
- Una franja sin compuerta superada usa el uniforme.

### 6.6 Compuertas de aceptación (para que un peso o selector pase de diseño a candidato)

1. ≥30 días válidos por franja y familia, y ≥10 episodios independientes.
2. Mejora del Brier o del CRPS frente al uniforme con un IC del 90 % por *bootstrap* de bloques que **excluya 0**.
3. Mismo signo de la mejora en las dos mitades temporales del piloto.
4. Ninguna degradación significativa en otra franja ni en otro estrato.
5. Revisión independiente (`testing-reality-checker`, `academic-statistician`) y decisión expresa del titular.

Superarlas **no** autoriza a cambiar el motor: solo habilita la propuesta.

### 6.7 Qué no se hace

- No se ajustan umbrales ni pesos con los mismos datos con que se evalúan.
- No se puntúan importaciones retrospectivas como prospectivas.
- No se presenta ningún resultado como habilidad verificada: la salida mantiene `verification_status=EXPLORATORY_UNCALIBRATED`.
- No se sustituyen avisos oficiales (AEMET, Meteocat, Météo-France, SMA).

### 6.8 Observaciones OBS-NET en la verificación

- **Ledger:**
  - una observación de clase B entra como `source_type=instrument` con `qc=UNKNOWN` hasta que el titular declare su criterio de control de calidad. Con `UNKNOWN`, el ledger la **excluye** de la puntuación;
  - los informes de foros son `community` y nunca cuentan.
- **Control de calidad mínimo de clase B** (`OBS-NET.md` §6):
  - coordenadas y altitud del operador;
  - rango físico, persistencia (anemómetro helado), saltos y coherencia T ≥ Td;
  - contraste con vecinos de clase A a la misma cota, por hora del día;
  - sesgo de radiación diurna en pantallas pasivas.
- **Variables utilizables de clase B:**
  - **T, HR y Tw:** sí;
  - **precipitación:** solo sí o no, por la infraestimación, los falsos vuelcos y el calefactor;
  - **viento:** no se usa contra modelos a 10 m, porque los anemómetros están a 1,5–2 m.
- **Puntuación:** tres resultados por métrica: **solo A**, **solo B** y **A + B**. Una conclusión que solo se sostiene con B se declara así. Los duplicados entre redes se resuelven antes (`OBS-NET.md` §5): una estación cuenta una sola vez.

### 6.9 Ventanas de innivación artificial (verificación específica)

Verifica la **condición atmosférica** que permite producir nieve, no la nieve producida ni su calidad: no se usan
datos de explotación de las estaciones de esquí ni se convierte nieve producida en natural.

**Bulbo húmedo:**
- La misma función para observación y pronóstico: `wet_bulb_psychro` (`src/weather_core.py:29`), ecuación
  psicrométrica a la presión real.
- **Observación:** T, HR y la presión de la estación. Sin barómetro, presión estándar por altitud
  (`pressure_hpa_at`), declarada en el par.
- **Pronóstico:** T y Td del modelo, y presión estándar a la altitud del sitio, que es lo que hace el motor.
- El **error del bulbo húmedo** (MAE y sesgo horarios) se informa aparte de las ventanas.

**Evento:**
- W_k(d) = existe en la **noche d → d+1**, de 18:00 a 10:00 hora local (CET/CEST), un tramo de **≥ N horas
  consecutivas** con Tw ≤ k.
- Umbrales k = −2 °C (marginal), −4 °C (eficiente) y −6 °C (muy favorable).
- N = **4 h** como definición principal, con sensibilidad a 2, 6 y 8 h (D-M5).
- Una hora sin observación válida **rompe el tramo**: nunca se rellena. Una noche con más de 2 horas sin dato no
  se puntúa.

**Métricas por umbral, franja de plazo y estrato:**

| Tipo de pronóstico | Métricas |
|---|---|
| Determinista | POD, FAR, CSI y sesgo de frecuencia. Error de **duración** (horas con Tw ≤ k previstas frente a observadas, MAE). Error de **inicio** (en horas) cuando el evento ocurre en los dos |
| Ensemble (fracción cruda de miembros) | Brier con descomposición y diagrama de fiabilidad. Siempre **sin calibrar**: no es P(evento) |
| Referencias que hay que superar | Persistencia (la noche anterior observada) y climatología de la estación por quincena, con la misma definición |

**Estratos propios:**
- **Altitud:** menos de 1.600 m, 1.600–2.000 m y más de 2.000 m.
- **Inversión observada en la noche:** T del valle (Das o Puigcerdà) menor que T a 2.200–2.500 m (Malniu o Tosa d'Alp)
  en al menos 3 horas. Es el caso que Formigal y la cubeta de Das señalan como crítico; un gradiente constante no
  lo representa.
- **Régimen:** §6.4.
- **Viento:** las horas con racha observada por encima de un umbral operativo (pendiente; no se fija sin datos
  de las estaciones de esquí) se informan aparte. **No se combinan** con el evento en v0.2.

**Prerrequisitos técnicos** (propuestas, cada una en su PR):
- variable `wet_bulb_c` en el esquema del ledger (hoy no existe);
- congelar en sombra la Tw horaria prevista en los puntos con estación;
- en el ledger de 15 días, el umbral de nieve (hoy) más el evento W_k por miembro.

### 6.10 Clases de resultado (nunca se mezclan)

| Clase | Definición | Dónde vive | Puede aparecer en la interfaz como |
|---|---|---|---|
| **Observado** | Medida instrumental con su control de calidad | Ledger (`observation`) y fuentes | Observación, con su red y su edad |
| **Prospectivo** | Pronóstico congelado antes de su ventana (`PROSPECTIVE`) | Ledger privado | Solo tras superar las compuertas del §6.6 |
| **Retrospectivo** | Pronóstico reconstruido o importado después (`HINDCAST`), reanálisis | Fuera del ledger prospectivo | Nunca como habilidad prospectiva |
| **Experimental** | Sombras (AIFS dentro de ECMWF), proxies (T_s), estudios | Ledger privado o `docs/` | No se muestra hasta que lo revise el titular |

Cada informe declara a qué clase pertenece cada cifra.

## 7. Piloto del invierno 2026–27

- **Ventana:** desde la activación hasta el 30-04-2027. Con ≈120–150 días, las franjas cortas pueden superar la compuerta 1; las de 168–240 h probablemente no, en una sola temporada. Esto es SUPUESTO y depende de los días con la observación disponible.
- **Requisitos previos:**
  - activar DATA-PERSIST (#91: `vars.ARCHIVE_REPO` y `secrets.ARCHIVE_TOKEN`) y superar su lista de
    aceptación (#96);
  - ledger privado en la máquina del ciclo (`METEO_LEDGER`); D-M3 ya está aplicada en sombra (#98);
  - congelar este protocolo (v1.0) antes del primer par;
  - para el §6.9: variable `wet_bulb_c` en el ledger y Tw congelada;
  - para la clase B: permisos de CYNP y MeteoCadí.
- **Productos:** un informe mensual descriptivo (tablas por franja y familia, n, IC) en `docs/datos/modelos-piloto/`, sin pesos operativos.
- **Riesgo conocido:** cada día sin ciclo de archivo reduce *n* y se declara, nunca se rellena.

## 8. Decisiones del titular

| ID | Decisión | Opciones | Recomendación |
|---|---|---|---|
| D-M1 | AIFS ENS en el ensemble de 15 días | — | **Aplicada en sombra el 30-11** (#98): dentro de ECMWF, fuera de la mezcla operacional |
| D-M2 | Tercera familia para los días 6–15 | CMC (`gem_global_ensemble`) / MOGREPS-G / no | **CMC**, primero en sombra: es la única medida con 16 días. MOGREPS-G llega a unos 10. Requiere autorización |
| D-M3 | Congelación de pronósticos del Pirineo | — | **Aplicada el 30-11 (b): en sombra dentro del ciclo** (#98) |
| D-M4 | Desnivel máximo sitio–estación | 150 m, sensibilidad a 50 y 100 m | Propuesta del titular del 30-11; se confirma al congelar |
| D-M5 | *N* horas de la ventana | 4 h, sensibilidad a 2, 6 y 8 h | Propuesta del titular del 30-11; se confirma al congelar |
| D-M6 | Regímenes | Ocho sectores de 45°, sensibilidad a cuatro | Propuesta del titular del 30-11; se confirma al congelar |
| D-M7 | *n₀* de la contracción | 60 | Propuesta del titular del 30-11; se confirma al congelar |
| D-M8 | Mostrar modelos, pesos efectivos y discrepancias en la interfaz nueva | Sí | Propuesta del titular del 30-11. **No se despliega la UI nueva** hasta superar sus revisiones |
| D-M9 | Clase B (CYNP, MeteoCadí) en la verificación | Sí, con permiso y control de calidad / no | Sí, con las condiciones del §6.8 |
| D-M10 | Variable `wet_bulb_c` en el ledger | Sí / no | Sí: necesaria para el §6.9 |

## 9. Lo no cubierto

- No se ha medido ninguna habilidad: este documento no contiene resultados.
- El acceso a HARMONIE-AEMET, WRF-Meteocat, AROME-PI y PEARP es UNKNOWN. MOGREPS-G y CMC sí están disponibles (§4).
- El umbral de viento operativo de los cañones de nieve no se fija sin datos de las estaciones de esquí.
- La composición por plazo de `ncep_gefs_seamless` es UNKNOWN.
- No se ha revisado el dominio de Portinatx (`portinatx_degen.py` ya usa AIFS ENS y AIGEFS); el informe trata solo el Pirineo oriental.
- Falta la verificación independiente (a partir del 2-12, según la agenda de `docs/ux-review/UI-00/BRIEF-NEXUS.md`).

## Referencias

- Open-Meteo, *Ensemble API*: https://open-meteo.com/en/docs/ensemble-api
- ECMWF, *AIFS Machine Learning data*: https://www.ecmwf.int/en/forecasts/dataset/aifs-machine-learning-data
- `docs/FORECAST-LEDGER-P0.md`, `docs/DATA-PERSIST.md` (#91) y `docs/GEO-07-PROTOCOLO.md`.

## Registro de versiones

| Fecha | Versión | Cambio |
|---|---|---|
| 29-11-2026 | v0.1 | Auditoría del motor, brechas e inventario; protocolo pre-registrado; piloto; D-M1 a D-M8 |
| 30-11-2026 | v0.2 | D-M1 y D-M3 aplicadas en sombra; CMC y MOGREPS-G medidos; OBS-NET y clases de observación (§6.1, §6.8); ventanas de innivación (§6.9); clases de resultado (§6.10); propuestas del titular para D-M4 a D-M8; D-M9 y D-M10. Sin congelar |
