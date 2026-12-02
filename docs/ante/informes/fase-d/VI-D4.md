# Informe VI-D4 · Física de la nieve: producción y conservación

**Revisor:** independiente (Ante/NEXUS), solo lectura. **Checkout:** `/home/claude/wt-ante` en `main 6c473aa` («Merge pull request #130»). **Fecha:** 2-dic-2026.
**Alcance:** `scripts/geo05_simulador.py` (`f_produccion`, `produccion_activo`, `conservacion` y el bloque de conservación de `simular`), `tests/test_geo05_simulador.py` y `docs/SNOWMAKING-INTELLIGENCE.md` §7–9. Para entender las unidades del índice de radiación también he leído `scripts/geo05_relieve.py:60-89`, y para la presentación, `lab/v07/simulacion.js:14-27`.
**Ausente:** no se ha editado nada en el checkout. Los scripts de comprobación están en `/tmp/d4chk/` (fuera del repositorio).

---

## 1. Perfiles, hashes y hueco declarado

| Perfil | Ruta | SHA-256 comprobado | Coincide con el paquete |
|---|---|---|---|
| `specialized-model-qa` | `/tmp/ante/specialized/specialized-model-qa.md` | `effef0d607e8955ff846e1c264237d6d14dd573bcfd02c191e126868c3cbffde` | Sí (`effef0d607e8955f`) |
| `academic-statistician` | `/tmp/ante/academic/academic-statistician.md` | `4b023595c59becec2026cab38807f835e48e280885f9cd381bab7845cbf4280c` | Sí (`4b023595c59becec`) |

Del primer perfil adopto la independencia, la replicación con un script propio, la evidencia ligada a cada hallazgo y la cuantificación de su impacto. Del segundo, la cadena de interrogación (medida → muestra → comparación → análisis → inferencia), la regla «la incertidumbre es el resultado» y la separación entre supuesto y dato.

**Hueco declarado (OBSERVADO):** el toolkit no tiene ningún perfil de física de la nieve ni de nivología. Busqué `snow|niv|glaci|hydro|meteo|climat` en todas las divisiones y solo aparece `meteo-convective-nowcasting-analyst`, que trata de convección y no de manto nivoso. Por eso uso los dos perfiles más próximos, que son de auditoría de modelos y de estadística. Revisan coherencia, unidades, órdenes de magnitud y propagación de UNKNOWN, **pero no sustituyen el juicio experto de campo**.

**Requieren un nivólogo humano** (o un especialista en producción de nieve), además de datos de campo:
- tasas de compactación de nieve producida según temperatura y carga;
- erosión y transporte por viento de nieve densa (≥ 400 kg/m³);
- albedo de la nieve producida y su envejecimiento;
- balance de onda larga en diciembre pirenaico;
- geometría real de los montículos y su fracción de huella;
- valores de campo de η;
- retención de agua líquida y rehielo;
- un orden de magnitud realista de la sublimación con viento.

## 2. Comandos y resultado real

```text
$ cd /home/claude/wt-ante && python -m unittest tests.test_geo05_simulador -v
test_conservation_cold_retains_warm_melts_and_compacts ... ok
test_every_assumption_has_reason ... ok
test_hydraulic_ceiling ... ok
test_production_fraction_and_water_temperature ... ok
test_resort_without_assets_is_unknown ... ok
test_unknown_tw_stays_unknown_and_wind_stops ... ok
Ran 6 tests in 0.000s — OK
```

**Integridad (OBSERVADO):**
- `sha256sum scripts/geo05_simulador.py` = `ff27b51ac5c4e9de…`. Coincide con el paquete, pero el paquete lo etiqueta como `geo05_simulador.py:conservacion`, cuando es el hash del **fichero entero**. El de la función sola (líneas 124-150) es `0daac053…`.
- `tests/test_geo05_simulador.py` = `62e3c79974cd43a7…` y `docs/SNOWMAKING-INTELLIGENCE.md` = `c9b13404261d70e5…`. Ambos coinciden.

**Comprobaciones propias** (`python3 -I /tmp/d4chk/chk.py`, `chk2.py`, `chk3.py`). Las salidas relevantes son estas.

Valores de f(Tw) con el agua de cada escenario:

| Escenario | Tw = −3 | Tw = −4 | Tw = −5 | Tw = −6 | Tw = −7 |
|---|---|---|---|---|---|
| Conservador | 0 | 0,06 | 0,31 | 0,56 | 0,81 |
| Central | 0,04 | 0,32 | 0,61 | 0,89 | 1 |
| Favorable | 0,33 | 0,67 | 1 | 1 | 1 |

Con Tw = −4 y escenario central, f vale 0,43 / 0,43 / 0,21 / 0 / 0 para agua a 0, 1, 4, 10 y 20 °C.

Conservación de una capa de 100 mm de SWE con meteo sintética constante; SWE en mm a 24 / 48 / 72 h:

| Caso | Conservador | Central | Favorable |
|---|---|---|---|
| Frío: t = −8, v = 1, rad = 2,69 | 99,9 / 99,8 / 99,7 | 99,9 / 99,9 / 99,8 | 100 / 99,9 / 99,9 |
| Cálido: t = +3 todo el día, rad = 2,69 | 82,3 / 64,6 / 46,9 | 87,3 / 74,5 / 61,8 | 91,1 / 82,3 / 73,4 |
| Solo radiación: t = −0,5, rad = 9,52 | 91,3 / 82,6 / 73,9 | 92,8 / 85,5 / 78,3 | 95,7 / 91,3 / 87,0 |
| Lluvia: 2 mm/h, t = +5 | 71,9 / 43,9 / 15,8 | 79,5 / 58,9 / 38,4 | 84,5 / 68,9 / 53,4 |
| Viento: 10 m/s, t = −8 | 77,7 / 60,2 / 46,5 | 88,0 / 77,3 / 67,9 | 94,8 / 89,9 / 85,2 |

La densidad en el escenario central pasa de 400 a 459 / 495 / 517 kg/m³ a 24 / 48 / 72 h, también a −8 °C.

**Salida comprometida** `lab/v07/datos/simulacion.json` (emitida el 1-dic 15:09 UTC), Grandvalira:

| Escenario | Capa inicial | Retenido 24 / 48 / 72 h |
|---|---|---|
| Conservador | 4,8 mm | 0 / 0 / 0 % |
| Central | 35,5 mm | 75,1 / 51,2 / 34,6 % |
| Favorable | 215,4 mm | 96,7 / 94,6 / 92,7 % |

## 3. Hallazgos

### D4-01 · P1 · La capa media repartida domina el resultado de retención

**Evidencia:**
- `geo05_simulador.py:224` reparte toda el agua de la primera ventana sobre `len(act) × area_influencia_m2`. Las pérdidas de `conservacion` (`:134-145`) son absolutas en mm.
- Con la meteo real de Grandvalira, las pérdidas a 72 h son casi idénticas en los tres escenarios. Con los parámetros centrales: grado-día 16,4 mm, radiativa 6,5 mm, lluvia 0,01 mm y sublimación 0,22 mm, es decir, unos 23 mm.
- Una capa de 4,8 mm desaparece entera aunque la meteo sea benigna.

**Descomposición (OBSERVADO, `chk2.py`):**

| Prueba | Retención a 72 h |
|---|---|
| Capa fija de 35,5 mm, parámetros conservador → favorable | 11 → 55 % |
| Parámetros centrales fijos, capa de 5 / 35,5 / 215 mm | 0 / 35 / 89 % |

La horquilla publicada (0 → 35 → 93 %) procede sobre todo del **espesor de la capa media** y no de la física de conservación de cada escenario.

**Sensibilidad a la fracción de huella del montículo φ** (valores ilustrativos de φ, SUPUESTO):

| Escenario | φ = 1 | φ = 0,5 | φ = 0,25 | φ = 0,1 |
|---|---|---|---|---|
| Conservador | 0 % | 0 % | 0 % | 34 % |
| Central | 35 % | 67 % | 84 % | 93,5 % |

Retención a 72 h en ambos casos. El sesgo va en el sentido que declara §9: la capa media **infravalora** la retención.

**Problema adicional (OBSERVADO):** la interfaz (`simulacion.js:20`) solo muestra `retenido_pct`. No muestra la capa inicial ni la pérdida absoluta, así que un «0 %» se lee como «no queda nieve».

**Recomendación:**
1. Publicar como salida principal la **pérdida potencial absoluta por unidad de superficie**, L₂₄/L₄₈/L₇₂ en mm de SWE. No depende de la capa y es la magnitud física que el modelo sí estima.
2. Publicar la retención como curva r(SWE₀) = max(0, SWE₀ − L)/SWE₀, o añadir φ como SUPUESTO explícito con su motivo.
3. No mostrar «% retenido» sin la capa inicial al lado.

**Esfuerzo:** M.

### D4-02 · P1 · La capa de conservación ignora el techo hidráulico

**Evidencia (OBSERVADO):**
- `:224` suma `series` (sin escalar ni limitar). En cambio, `agua_m3` y `espesor_medio_cm` (`:195-207`) usan `lim`.
- En el escenario favorable de Grandvalira, con 10 h al techo de 6.250 m³/h: capa sin techo 215,4 mm frente a 126,6 mm con techo, es decir, **+70 %**.
- Producción y conservación describen así dos cantidades de nieve distintas en la misma fila.

**Recomendación:** calcular `capa_swe` desde `lim` del ámbito `muestra_osm` y añadir un test de consistencia: la capa × el área debe ser ≤ el agua × η.

**Esfuerzo:** S.

### D4-03 · P1 · La fusión radiativa se suma al grado-día (doble cómputo) y el término está incompleto

**Evidencia (OBSERVADO):**
- `:134-137` aplica el grado-día y, además, `rad/7·(1−α)/L_F` entre las 9 y las 15 h siempre que t > −1 °C.
- Un factor grado-día empírico ya incorpora, de media, la aportación radiativa. Sumar otro término radiativo independiente de T cuenta dos veces la misma energía.
- `rad21dic` es la radiación **directa en cielo despejado** sobre el plano (`geo05_relieve.py:74-89`, τ = 0,75, sin difusa ni nubes). Sale en MJ/m²/día: mediana 2,69, rango 0-9,52 en la muestra.
- El término no tiene onda larga saliente ni contenido frío del manto, y se activa con un escalón. En 24 h con rad = 9,52: t = −1,00 da 99,6 mm y t = −0,99 da 92,5 mm.
- En Grandvalira, la radiación aporta 6,5 de los ~23 mm perdidos en 72 h (~28 %).

**Unidades:** correctas. Las MJ/m² divididas por 0,334 MJ/kg dan kg/m², es decir, mm, y la suma de 9 a 15 h (7 horas) reproduce exactamente el total diario. El defecto es físico, no dimensional.

**Recomendación:** sustituir el par por un índice de temperatura con radiación potencial del tipo Hock (1999), M = (MF + a_rad·I)·T solo si T > 0. Recalibrar MF a la baja si se mantiene un término radiativo. Como mínimo, marcar el término como cota superior de cielo despejado.

**Esfuerzo:** M.

### D4-04 · P1 · En conservación, UNKNOWN se convierte en cero o en un valor inventado

**Evidencia (OBSERVADO, `chk.py`):**
- `:131` `pr or 0.0` hace que la precipitación desconocida cuente como «sin lluvia».
- `:142` `(v or 0.0)` y `:144` `v is not None and v > 7` hacen que el viento desconocido cuente como «calma». En un caso seco con 10 m/s, la retención a 72 h pasa del **60,7 % al 100 %** con solo poner `v=None`.
- `:141` asigna un déficit de humedad de 0,5 cuando Tw es desconocida, un valor intermedio inventado.
- Solo la T desconocida corta el horizonte (`:132-133`); eso es correcto y lo he comprobado: con t = None en la hora 30, las 48 y 72 h salen None.
- Esto contradice «UNKNOWN no es cero» (CLAUDE.md §6).

**Fuera de alcance, mismo patrón:** en `produccion_activo` (`:100`), un viento desconocido no detiene el cañón.

**Recomendación:** si falta v, pr o Tw en una hora, devolver UNKNOWN o una banda min/max (pérdida con 0 y con el valor de escenario) y contar `horas_UNKNOWN` por término.

**Esfuerzo:** S.

### D4-05 · Info · Coherencia de unidades: correcta

**Verificado a mano y numéricamente (OBSERVADO):**
- **Fusión por grado-día:** `ddf/24·max(0,T)` se expresa en mm/h, coherente con mm/°C/día.
- **Lluvia sobre nieve:** `pr·4,18e-3·T/L_F`. Las mm de lluvia son kg/m², por la capacidad calorífica del agua (4,18e-3 MJ/kg/K) y por T dan MJ/m²; divididas por L_F (MJ/kg) dan mm de fusión. Ejemplo: 48 mm de lluvia a +5 °C funden 3,0 mm, un orden pequeño y físicamente esperable.
- **Capa:** m³ × 1000 kg/m³ × η / m² = kg/m² = mm.
- **Espesor:** mm / (kg/m³) × 100 = cm. Por ejemplo, 100 mm a 400 kg/m³ dan 25 cm.
- **Caudal:** l/s × 3,6 = m³/h.
- **L_F = 0,334 MJ/kg:** valor correcto.

### D4-06 · P2 · Faltan términos de masa y no están declarados

**Evidencia (OBSERVADO):**
- No se suma la nieve natural. Con t = −5 y pr = 2 mm/h, el SWE no aumenta.
- Con 0 < t ≤ 0,5 °C la lluvia no aporta calor.
- La lluvia no se añade a la capa: no hay retención líquida ni rehielo.
- No hay contenido frío. Tras noches a −8 °C, la fusión empieza en la primera hora con T > 0.
- La primera y la tercera ausencias sesgan la retención hacia abajo; la cuarta, hacia arriba. El sentido neto es UNKNOWN.

**Recomendación:** listar estas ausencias en `advertencias` y en §9. Sumar la nieve natural es trivial (S).

**Esfuerzo:** S.

### D4-07 · P2 · La redistribución domina con viento y no depende de la dureza

**Evidencia (OBSERVADO):**
- Se pierde un 0,5 %/h (central) siempre que el viento supere 7 m/s, es decir, ~11 %/día. En el caso frío con 10 m/s es el término dominante: retención del 68 % a 72 h en el escenario central.
- No depende de la densidad, la edad ni la cohesión. Que la nieve producida densa (400-500 kg/m³) sea mucho menos erosionable que la reciente es SUPUESTO físico razonable, sin calibrar aquí.
- Usa la mediana del viento de toda la muestra. No usa la exposición Sx de Winstral, que sí existe por cañón (E2).
- Hoy no influye en el resultado de Grandvalira (viento máximo de 1,5 m/s en la mediana).

**Recomendación:** condicionar el término a la densidad y la edad, usar Sx por cañón y tratarlo como redistribución, no como pérdida neta del dominio.

**Esfuerzo:** M.

### D4-08 · P2 · Compactación independiente de T, carga y fusión

**Evidencia (OBSERVADO):** la exponencial pasa de 400 a 517 kg/m³ en 72 h incluso a −8 °C. ρ_max = 550 en los tres escenarios. Solo afecta a `espesor_cm`, no a SWE ni a retención. Valorar la tasa real exige un nivólogo (UNKNOWN).

**Recomendación:** que τ dependa de T (más lenta en frío) o declarar la densidad final como banda.

**Esfuerzo:** S.

### D4-09 · P2 · f(Tw), temperatura del agua, η y ρ

**Evidencia (OBSERVADO):**
- f es continua, monótona y está acotada en [0, 1]. El umbral de arranque central (−2,5 °C de Tw) cae dentro del rango de −2 a −4 °C citado en el inventario.
- El efecto del agua es un desplazamiento lineal sin techo (SUPUESTO): con agua a 10 °C el arranque baja a −4,75 °C.
- η y ρ_prod no dependen de Tw ni del viento. Que en Tw marginal suban las pérdidas y la densidad es SUPUESTO físico, sin cuantificar aquí.
- Los escenarios alinean todos los parámetros en el mismo sentido (umbral, agua, η, ρ, ddf, albedo…). Son **esquinas del hipercubo**, no percentiles. No deben presentarse como el P10/P50/P90 que §7 reserva al futuro «Snowmaking Potential».

**Recomendación:** dejar escrito en §9 y en la interfaz que los escenarios no son percentiles. A medio plazo, hacer que η y ρ dependan de Tw.

**Esfuerzo:** S (texto) / M (modelo).

**Rangos de referencia** (no verificados en esta revisión, solo orientativos):
- factor grado-día de nieve del orden de 2,5-6 mm/°C/día;
- nieve producida reciente del orden de 300-500 kg/m³.

Los valores del código caen dentro de esos rangos. η queda sin rango de referencia por falta de una fuente que pueda citar con seguridad (UNKNOWN).

### D4-10 · P2 · Cobertura de tests insuficiente para la física

**Evidencia (OBSERVADO):**
- Los 6 tests pasan, pero ninguno ejercita los términos radiativo, de lluvia, de sublimación o de redistribución, ni las unidades, ni la consistencia capa ↔ techo hidráulico.
- El test cálido solo exige < 80 mm (`:45`).
- El caso frío usa rad = 0,5, pero t = −8 desactiva el término.

**Recomendación:** añadir tests de:
- valor exacto de cada término con entradas conocidas (por ejemplo, rad = 3,34 y α = 0,75 → 2,5 mm/día);
- propagación de UNKNOWN para v, pr y Tw;
- capa ≤ agua_lim·η/área;
- monotonía de la retención con SWE₀.

**Esfuerzo:** S.

### D4-11 · P2 · Ventana y presentación

**Evidencia (OBSERVADO):**
- Solo se conserva la primera ventana. El envejecimiento empieza al **final** de esa ventana, sin pérdidas durante la producción, y las ventanas posteriores (Grandvalira tiene tres) se ignoran. El título de la celda lo indica parcialmente.
- La ventana se corta en la primera hora sin ningún cañón activo, aunque esa hora sea UNKNOWN de Tw (`s[i]` falso para None).
- En la interfaz, el UNKNOWN de horizonte se pinta como «—» (`simulacion.js:20`), no como «UNKNOWN».
- La retención, calculada solo con la muestra, se muestra también en la fila de `flota_declarada`.

**Recomendación:** pintar «UNKNOWN» y mostrar la retención solo en la fila de muestra.

**Esfuerzo:** S.

### D4-12 · P2 · Etiqueta de hash en el paquete

**Evidencia (OBSERVADO):** `VI-D4.md:29` atribuye `ff27b51a…` a `:conservacion`, pero es el hash del fichero entero.

**Recomendación:** corregir la etiqueta.

**Esfuerzo:** S.

### Criterios de aceptación del paquete

| Criterio | Estado |
|---|---|
| Capacidad ≠ producción ≠ espesor esquiable | **Se cumple en el texto** (`advertencias`, §7 y §9, nombres `agua_m3`/`masa_nieve_t`/`espesor_medio_cm`). Riesgo residual: la cabecera «Espesor medio cm» y el «% retenido» sin capa se pueden leer como nieve esquiable (D4-01). |
| Fuera de horizonte = UNKNOWN | **Se cumple para T y el horizonte** (test `:46-47`; comprobado con t = None en la hora 30). **No se cumple para v, pr y Tw dentro del horizonte** (D4-04). La interfaz lo pinta como «—» (D4-11). |

## 4. No comprobado

- Validez física de los valores de los parámetros frente a medidas de campo: no hay observaciones (el paquete declara 0 retrospectivas y 0 prospectivas). Toda magnitud de pérdida es SUPUESTO.
- Cálculo de Tw y T de E3, índice Sx y geometría solar de E2 más allá de las unidades (paquetes D2/D3).
- Energía y bombeo (`:202`; `horas_marcha` cuenta horas con caudal parcial a potencia plena). Es fuera de alcance; se señala solo como posible sobreestimación.
- Ejecución completa de `main()` con datos nuevos y suite de CI del proyecto (`ruff`, `integrity.py`, `selftest`). Solo he ejecutado el test pedido.
- Aspectos de nivología listados en §1.

## 5. Veredicto

**ACEPTA CON RESERVAS.**

Las unidades son correctas, el horizonte desconocido se propaga como UNKNOWN y la separación capacidad/producción/espesor está declarada. Es aceptable como laboratorio experimental en sombra.

**Antes de mostrar «% retenido» como resultado** deben resolverse:
- **D4-01:** publicar la pérdida absoluta en mm y la capa inicial, o añadir φ;
- **D4-02:** calcular la capa con el techo hidráulico;
- **D4-03:** eliminar el doble cómputo radiación + grado-día;
- **D4-04:** propagar el UNKNOWN de v, pr y Tw.

Hoy la horquilla de retención publicada (0-93 %) refleja sobre todo el espesor de la capa media, no la conservación física.
