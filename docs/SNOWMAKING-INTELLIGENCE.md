# Snowmaking Intelligence: diseño (v0.2, laboratorio)

**Estado (30-11-2026):** diseño y primer panel en `lab/v07`. El panel se llama ahora **«Snowmaking Potential»**: muestra ventanas meteorológicas, **no** producción. **Experimental y
sin calibrar.** No es una recomendación de producción ni sustituye la decisión del equipo de pistas.

## 1. Pregunta que responde

> ¿En qué noches, en qué estación, en qué sector y a qué cota habrá ventanas continuas de bulbo húmedo
> suficientemente frío para producir nieve, y con qué acuerdo entre familias de modelos?

## 2. Unidades de análisis

| Nivel | Definición | Estado |
|---|---|---|
| **Estación** | Las 6 del dominio oriental (Masella, La Molina, Font-Romeu, Les Angles, Formiguères y Porté-Puymorens). Grandvalira y Pas de la Casa, cuando haya puntos | Hecho (6) |
| **Cota** | 1600, 1900, 2200 y 2500 m. Hoy, temperatura bajada con gradiente fijo | Hecho, con el límite del gradiente fijo |
| **Sector** | Zona de producción con orientación y posición topográfica: fondo, ladera o collado | **Pendiente** de la cartografía de cada estación y del inventario de cañones (`INNIVACION-INVENTARIO.md`) |

## 3. Entradas

1. **Ventanas por ensemble** (`scripts/nwp_experimental_10d.py`): fracción de miembros con ≥ 4 h seguidas de
   Tw ≤ −2, −4 y −6 °C por noche (17–09 UTC), por familia (ECMWF, NCEP, CMC y UKMO) y en media uniforme.
2. **Campos de mesoescala** (`atmos_fields.py`, ASI-01): Tw, viento, racha e isocero a unos 4 km. Sirven de
   contexto espacial y de viento: el viento fuerte reduce el rendimiento y transporta la nieve producida.
3. **Pendiente:** Tw observada (XEMA, Météo-France y, con permiso, CYNP), riesgo de inversión y cubeta fría
   (GEO-01b), y la DWD Tw de ICON-EU-EPS (NWP-08) cuando esté validada.

## 4. Clases de ventana (umbrales genéricos, **sin calibrar**)

| Tw | Lectura |
|---|---|
| ≤ −2 °C | Producción marginal posible, según el equipo |
| ≤ −4 °C | Producción eficaz habitual |
| ≤ −6 °C | Producción muy eficiente |

Son referencias genéricas del sector, no umbrales de ninguna estación concreta. Cada estación tiene equipos y
umbrales propios (sección 6).

## 5. Límites conocidos

- **Gradiente fijo:** las ventanas por cota no ven las inversiones. En noches de cubeta fría, el fondo del valle
  puede estar más frío y la ladera media más templada de lo que dice el panel.
- **Resolución:** los ensembles globales (~25 km) dan el mismo valor a estaciones cercanas. En el panel del
  30-11, Masella y La Molina coinciden, y también Font-Romeu, Les Angles y Formiguères. **No** es un acierto:
  es la misma celda del modelo.
- **Sin humedad observada** no hay verificación de Tw. ICON-EU-EPS y AIGEFS no aportan Tw en Open-Meteo.

## 6. Siguiente paso

1. Inventario técnico por estación (`docs/INNIVACION-INVENTARIO.md`): cañones, sectores, umbrales de arranque
   y capacidad de agua. La mayor parte necesita a las propias estaciones.
2. GEO-05 (protocolo de producción de nieve): ventanas previstas frente a producción real declarada, con
   protocolo congelado antes de mirar los datos.
3. Puerta de publicación: la misma que la v0.7 (QA, accesibilidad, verificación independiente y decisión del
   titular).

## 7. v0.2: de ventanas meteorológicas a potencial y producción (diseño, 30-11-2026)

Adopta la propuesta del informe externo del titular, con sus cifras verificadas en `INNIVACION-INVENTARIO.md`.
Se separan **cinco cantidades** que hoy no deben mezclarse:

| Capa | Pregunta | Datos | Estado |
|---|---|---|---|
| 1. Aptitud meteorológica | ¿Hay Tw suficiente, cuánto tiempo y con qué acuerdo entre modelos? | Ensembles, Tw y viento | **Hecho** (panel actual) |
| 2. Capacidad hidráulica | ¿Cuánta agua se puede mover a la vez? | Salas de bombas, balsas y tuberías (Grandvalira: 6.250 m³/h) | Esquema listo; datos de cada estación pendientes |
| 3. Capacidad del cañón | ¿Cuánta agua admite cada cañón en esas condiciones? | Q_w = f(Tw, T_agua, presión, HR, viento, ajuste) | **Sin curvas públicas auditables**: hace falta telemetría o curvas de puesta en servicio |
| 4. Rendimiento | ¿Cuánta nieve útil sale del agua? | V_nieve = ρ_agua·Q_w·Δt·η_congelación / ρ_nieve | η y ρ_nieve como distribuciones, no como un factor fijo |
| 5. Conservación | ¿Cuánta queda a 24, 48 y 72 h? | S(t+1) = S + V − fusión(T, SW, LW, U, HR, lluvia) − viento − pisado | Pendiente (GEO-01b y GLO-30 para pendiente, orientación y radiación) |

Energía: E = ventilador + compresor + calefacción + bombeo (ρ·g·Q·H/η) + refrigeración + distribución. Comparar «kW
por cañón» sin el bombeo ni el aire central es engañoso.

**Productos y nombres:**
1. **Snowmaking Potential**: P10, P50 y P90 de agua y nieve **potenciales** por sector, condicionados por Tw, agua,
   viento y capacidad hidráulica. Solo con datos de las estaciones.
2. **Snowmaking Expected Production**: calibrada por modelo de cañón. **Solo** después de una temporada de captura
   prospectiva más telemetría, con el protocolo GEO-05 congelado y verificación independiente.

**Reglas:**
- Las mejoras del feldespato (Laboratori de la Neu) y las de los fabricantes **no** entran como coeficientes hasta
  tener curvas publicadas o medidas propias.
- El umbral de −2 °C del panel sigue siendo exploratorio.
- Orden de validación propuesto:
  1. **La Molina** (ciencia publicada e instrumentación);
  2. **Grandvalira** (escala hidráulica);
  3. **Masella** (587 cañones en 1600–2535 m: inversión, orientación y conservación).

## 8. Laboratorio microclimático por cañón (GEO-05 E3, 1-dic-2026)

**Archivos:**
- Motor: `scripts/geo05_microclima.py`.
- Datos para el laboratorio: `lab/v07/datos/innivacion.json`.
- Capa: `lab/v07/innivacion.js`, sección «GEO-05 · Innivación por cañón».

| Variable | Resolución | Procedencia |
|---|---|---|
| Cota, pendiente, orientación, TPI | 30 m | GLO-30 (E2) |
| Posición del cañón | Individual | OSM, clase C (E2) |
| T y Td | Horaria, 96 h | Perfil vertical de 4 modelos (AROME/ARPEGE vía `meteofrance_seamless`, ICON, ECMWF IFS 0,25°, GFS) por celda de 0,04° |
| Tw | Individual y horaria | Ecuación psicrométrica a la presión de la cota |
| Exposición al viento | Individual y sector | Sx de Winstral (E2) × viento del modelo |
| Radiación potencial | Individual (21-dic) | Relieve y geometría solar (E2) |
| Temperatura del agua | Escenario | Se aplica en E4, no en E3 |
| Capacidad de producción | — | UNKNOWN salvo ficha (E1); se aplica en E4 |

**Diferencias con el panel por cotas de Fase C:**
- No se baja la temperatura con un gradiente fijo. Se interpola dentro del perfil del modelo (2 m y 850/800/750/700 hPa), de modo que se conservan las inversiones que el modelo resuelve.
- Por debajo de la superficie del modelo se usa el valor de 2 m y se cuenta como `bajo_superficie_modelo`. Afecta a meteofrance_seamless (49 % de las horas), icon_seamless (55 %), GFS (19 %) y ECMWF (7 %). La causa principal es agrupar en celdas de 0,04° con una sola superficie de modelo (una celda reúne 262 cañones en 808 m de desnivel), no los fondos de valle (VI-D2, D2-04).
- Las horas sin perfil (las 2 últimas de AROME) quedan UNKNOWN.

**Incertidumbre visible:**
- Tw central = mediana de los modelos sin corrección.
- Banda = mínimo y máximo de 4 modelos × 3 escenarios de microclima: enfriamiento en hondonadas de 0, 1 y 2 °C por cada 100 m de TPI negativo, solo de noche y con calma.

**Clases** (propuesta del titular, sin calibrar): ≤ −6 óptima · −6…−4 eficiente · −4…−2 limitada · −2…−1 marginal · > −1 desfavorable. Indican favorabilidad meteorológica relativa, no rendimiento de máquina.

**Capas que la interfaz distingue siempre:**
1. Posiciones cartografiadas (OSM).
2. Modelos de máquina identificados: hoy 0 de 624.
3. Cobertura oficial: solo agregada, porque no existe geometría por pista.
4. Zonas UNKNOWN: estaciones con límite pero sin cañones en OSM, dibujadas con trama y la leyenda «no significa que no existan».

**Primera ejecución** (1-dic 15 UTC, horizonte de 96 h): 624 cañones en 10 celdas de perfil, con los 4 modelos disponibles. Masella, entre 1.740 y 2.260 m, pasa casi todo el horizonte por encima de −2 °C. Grandvalira tiene 1.838 ventanas de 4 a 22 h entre sus cañones, sobre todo en cotas altas (corregido tras VI-D6: la versión anterior decía «de 5 a 15 h»). Es un pronóstico en sombra: no se ha verificado contra producción observada.

## 9. Simulador acoplado y conservación (GEO-05 E4, 1-dic-2026)

`scripts/geo05_simulador.py` → `lab/v07/datos/simulacion.json` → sección del laboratorio «Simulador hidráulico, energético y de conservación».

**Cuatro subsistemas acoplados:**
1. **Meteorología (E3):** Tw, T, viento y precipitación horarios por cañón. La temperatura del agua retrasa el arranque 0,25 °C de Tw por cada °C por encima de 1 °C (supuesto).
2. **Hidráulica:** el caudal simultáneo declarado por la estación (clase A: Grandvalira 6.250, Pal 1.640 y Arcalís 950 m³/h) es el techo de la suma de caudales. Sin ese dato, la estación queda `hidraulica_UNKNOWN`. El almacenamiento no se modela porque no hay volúmenes útiles verificados.
3. **Producción:** caudal por cañón = q_nom × f(Tw), con paro por viento.
   - Energía = potencia de máquina × horas de marcha + bombeo por m³.
   - La potencia es la de la ficha TR10/TT10 (22 kW, clase B), aplicada a todo cañón porque el modelo real es UNKNOWN.
4. **Conservación (experimental):** una capa evoluciona a 24, 48 y 72 h por:
   - fusión por grado-día;
   - fusión radiativa con el índice de E2;
   - lluvia sobre nieve;
   - sublimación ligada al viento y al déficit de humedad;
   - redistribución con viento de más de 7 m/s;
   - compactación exponencial.

**Salidas:** volumen de agua consumida, masa de nieve, equivalente en agua, volumen de nieve, energía, espesor medio sobre el área de influencia, y porcentaje retenido a 24/48/72 h.

**Escenarios.** Conservador, central y favorable. Cada parámetro tiene su motivo en `MOTIVOS` y un test exige que ninguno quede sin justificar. El caudal nominal (3/5/8 l/s) es un **supuesto**: TechnoAlpin y MND no publican caudal, y el máximo de DEMACLENKO (12 l/s) solo sirve de cota superior.

**Ámbitos separados:**
- `muestra_osm`: solo los cañones cartografiados.
- `flota_declarada`: la muestra escalada a la flota oficial. Supone que la muestra es representativa (SUPUESTO). Hoy solo existe para Masella (51 → 587, ×11,5). Grandvalira no tiene cifra oficial verificada (~1150 es clase C).

**Primera ejecución** (96 h desde el 1-dic 15 UTC):

| Estación | Conservador | Central | Favorable |
|---|---|---|---|
| Masella | 0 m³ | 0 m³ | 305 m³ (muestra) · 3.514 m³ (flota) |
| Grandvalira (muestra) | 9.100 m³ | 43.053 m³ | 142.065 m³ (10 h al techo hidráulico) |

- Masella: la Tw prevista no baja del umbral de arranque en los escenarios conservador y central. Es un resultado meteorológico, no una falta de dato.
- La horquilla de Grandvalira cubre más de un orden de magnitud. **Esa amplitud es el resultado:** con los datos de entrada actuales, el sistema no puede afinar más.
- Las otras siete estaciones son UNKNOWN, no cero.

**Limitaciones:**
- La conservación usa una capa media repartida y las pérdidas en mm son absolutas, así que las capas finas desaparecen enteras. Los montículos reales retendrían más.
- Ningún resultado está verificado contra producción observada; eso corresponde a E5.
- Capacidad nominal ≠ producción efectiva ≠ espesor esquiable.


## 10. Revisión independiente Fase D (2-dic-2026): correcciones aplicadas

Los seis paquetes VI-D1 a VI-D6 aceptan **con reservas** y ninguno da P0. Los informes están en `docs/ante/informes/fase-d/`. Correcciones aplicadas en este cambio:
- **Mediana verdadera** de los modelos (con 4 modelos, media de los dos centrales). Antes se tomaba el valor central superior, con sesgo cálido. Lo señalaron VI-D2 y VI-D6. El `innivacion.json` del 1-dic se generó con la versión anterior; la siguiente ejecución lo regenerará.
- **La capa de conservación respeta el techo hidráulico (D4-02).** El **techo se prorratea** a la muestra con los 795 cañones simultáneos declarados (D3-02): 6.250 → 4.505 m³/h para 573 cañones.
- **UNKNOWN ya no se convierte en cero en el simulador (D6-05, D4-04):**
  - el viento y la lluvia desconocidos se cuentan (`horas_viento_UNKNOWN`, `horas_sin_dato`);
  - la sublimación solo se calcula con viento y Tw conocidos.
- **Pérdida absoluta (`perdida_mm`)** a 24/48/72 h junto al porcentaje retenido (D4-01). Es la magnitud comparable entre escenarios.
- El motivo de `q_nom` incluye el contraste de 2,2 l/s de media que implican los datos de Grandvalira (D3-01).

Resultado regenerado para Grandvalira, muestra OSM, 96 h desde el 1-dic 15 UTC:

| Escenario | Agua | Capa inicial | Retenido 24 / 48 / 72 h | Pérdida a 72 h |
|---|---|---|---|---|
| Conservador | 9.100 m³ | 4,8 mm | 0 % | 4,8 mm |
| Central | 39.731 m³ | 32,6 mm | 73 / 47 / 29 % | 23,2 mm |
| Favorable | 124.612 m³ | 100,7 mm | 93 / 88 / 84 % | 15,7 mm |

**Pendiente de método, pasa a F2:**
- D2-01: anclaje de los modelos *seamless*, cuya superficie no corresponde a la fuente de la T a 2 m.
- D2-02: la inversión superficial nocturna se interpola como aire libre.
- D2-03: no está demostrado que el perfil resuelva el caso del 28–29-nov.
- D4-03: doble cómputo entre radiación y grado-día.
- D1-02: candidatas de pista por punto medio (pasa a F7).
