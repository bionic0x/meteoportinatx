# OBS-QC-DAVIS · Protocolo de control de calidad para estaciones Davis (clasificación B0–B3 por variable)

**Fecha:** 30-11-2026. **Estado:** diseño **implementado** (`src/obs_qc.py`, OBS-03) y pendiente de revisión
independiente (Ante/NEXUS). Sin datos reales evaluados todavía: las pruebas son sintéticas.

**Ámbito:** estaciones privadas de clase B (`MODELOS-PIRINEO-PROTOCOLO.md` §6.8): Clima y Nieve Pirineos,
MeteoCadí y cualquier Davis Vantage Pro2 o Vue con permiso del operador.

**Regla de fondo:** la calidad se juzga **por estación y por variable**, no por si la red es oficial o privada.
Una estación puede tener la T en B3 y la lluvia en B1.

## 1. Clases

| Clase | Significado | Uso permitido |
|---|---|---|
| **B0** | No utilizable: sin permiso, sin metadatos mínimos, o con fallos que invalidan la variable | Ninguno. No se muestra como dato |
| **B1** | Cualitativa | Contexto y presencia o ausencia (llueve o no, hiela o no). Nunca cifras de verificación |
| **B2** | Cuantitativa con restricciones conocidas | Se muestra con su advertencia y se verifica **por separado** (resultado «solo B»). No entra en el aprendizaje |
| **B3** | Comparable a la referencia en esa variable, con evidencia sostenida | Verificación conjunta A + B. El **aprendizaje adaptativo** sigue cerrado hasta la revisión independiente y la decisión del titular |

**El aprendizaje adaptativo (pesos, calibración, umbrales) no usa nunca datos B0–B2**, ni datos B3 sin revisión
independiente. Es la condición del titular: no aprender con datos sin validar.

## 2. Metadatos mínimos (sin ellos, B0 en todas las variables)

| Campo | Fuente aceptable |
|---|---|
| Coordenadas (±50 m) y altitud (±10 m) | El operador. No vale el geocódigo del pueblo |
| Modelo de estación y consola o registrador | El operador |
| Pantalla de radiación: pasiva o aspirada (ventilador de 24 h) | El operador o una foto |
| Altura del sensor de T y HR, y del anemómetro | El operador |
| Pluviómetro: calefactado o no, y resolución (0,2 mm) | El operador |
| Entorno: suelo, distancia a edificios y árboles, exposición, cubierta de nieve | Una foto y una ficha |
| Software y zona horaria del sello temporal (WeatherLink, WeeWX) | El operador y una comprobación (§3.7) |
| Fecha de instalación y de cada cambio o calibración | Bitácora del operador |

## 3. Pruebas automáticas (por hora y por variable)

Cada prueba deja una marca: **PASA**, **DUDOSO** o **FALLA**. Ninguna rellena ni corrige un dato.

1. **Rango físico:**
   - T entre −40 y +40 °C;
   - HR entre 1 y 100 %; un valor por encima de 100 % se marca, no se recorta;
   - P entre 500 y 1.100 hPa;
   - lluvia horaria entre 0 y 80 mm;
   - racha entre 0 y 70 m/s.
2. **Salto:** |ΔT| > 6 °C en 10 min o > 10 °C en 1 h sin un frente que lo explique queda DUDOSO. Lo mismo con
   |ΔHR| > 40 % en 10 min.
3. **Persistencia:**
   - T idéntica más de 6 h, o HR clavada en 100 % o en un mismo valor más de 24 h fuera de niebla documentada:
     DUDOSO;
   - viento igual a 0 durante más de 12 h con racha 0 (anemómetro helado): FALLA.
4. **Coherencia interna:** Td ≤ T; Tw entre Td y T; las máximas y mínimas diarias, coherentes con la serie
   horaria.
5. **Coherencia espacial** frente a vecinas de clase A (XEMA, Météo-France, SMA), a menos de 25 km y menos de
   300 m de desnivel, separando:
   - **día y noche:** el sesgo diurno con sol y viento flojo delata una pantalla pasiva;
   - **régimen:** en noches de inversión, la discrepancia con una vecina de ladera es física, no un error. Se
     compara con vecinas de la **misma posición topográfica** (fondo de valle con fondo de valle).
6. **Sesgo de radiación** (solo T): diferencia de máximas con la vecina A en días de cielo despejado y viento
   inferior a 2 m/s. Si la mediana pasa de +1,0 °C, la T diurna queda en B2 como máximo; la T nocturna puede
   seguir en B3.
7. **Reloj y zona horaria:** desfase respecto a la vecina A, estimado por correlación cruzada de la T horaria. Un
   desfase de 1 h (el típico CET/CEST mal configurado) se corrige **solo** si el operador lo confirma; si no,
   DUDOSO.
8. **Lluvia:**
   - los vuelcos nocturnos aislados de 0,2 mm con HR de 100 % y T cerca de 0 °C (rocío o escarcha) se marcan;
   - con calefactor (de octubre a mayo), la llovizna se infraestima;
   - lluvia en forma de nieve sin calefactor: FALLA ese día.
9. **Viento:** un anemómetro a menos de 10 m **nunca** pasa de B2 contra modelos a 10 m.
10. **Duplicados:** una estación que aparece en varias plataformas cuenta una vez (`OBS-NET.md` §5).

## 4. Asignación de la clase por variable

La clase se revisa **por temporada**, con al menos 60 días con dato y vecina A comparable.

| Variable | B3 si… | B2 si… | B1 si… | B0 si… |
|---|---|---|---|---|
| **T** | Metadatos completos; ≤ 2 % de horas DUDOSO o FALLA; sesgo nocturno frente a la vecina A de la misma posición ≤ 0,5 °C con DE ≤ 1,0 °C; sesgo de radiación ≤ 1,0 °C (o pantalla aspirada) | Sesgo o dispersión mayores pero estables y documentados | Solo sirve para heladas sí o no | Sin metadatos o con FALLA sistemático |
| **HR** | Ídem, con un sesgo de HR ≤ 5 % y sin saturación persistente | Saturación frecuente u otra deriva conocida | Solo niebla o húmedo sí o no | Sensor degradado (HR clavada) |
| **Tw** (derivada) | T **y** HR en B3, y presión observada o estándar declarada | T o HR en B2 | — | T o HR en B0 o B1 |
| **P** | Barómetro con sesgo ≤ 1 hPa frente a la vecina A reducida a la misma cota | Sesgo estable mayor | — | Sin barómetro o con deriva |
| **Lluvia** | Rara vez: pluviómetro contrastado con uno oficial al lado (≤ 15 % de error en acumulados mensuales) | Calefactado o no, con infraestimación documentada | **Por defecto en CYNP** (sí o no) | Lluvia sólida sin calefactor |
| **Viento** | Nunca contra modelos a 10 m | Anemómetro a 10 m bien expuesto | **Por defecto** (1,5–2 m) | Anemómetro helado o tapado |
| **Nieve** | Nunca con sensores Davis | — | Observación manual documentada | Sin sensor |

**Clase inicial por defecto, mientras no haya evaluación:**
- CYNP: T en B2 (pantalla pasiva y altitud de la tabla), lluvia en B1, viento en B1. Hoy no publica HR, así que
  HR y Tw no aplican.
- MeteoCadí: todo en B0 hasta tener coordenadas, permiso y licencia.

## 5. Procedimiento y registro

1. **Ficha por estación** en el almacén privado: metadatos y bitácora. En el repositorio solo va la clase y la
   fecha de evaluación, sin datos personales del operador.
2. **Evaluación por temporada:** se aplican las pruebas del §3 a la temporada anterior completa y se asigna la
   clase por variable con la tabla del §4.
3. **Degradación inmediata:** un FALLA sistemático durante 24 h baja la variable a B0 hasta que el operador
   resuelva el problema. Una subida de clase nunca es inmediata: espera a la siguiente evaluación.
4. **Revisión independiente** de cada subida a B3 (`testing-reality-checker`, `academic-statistician`).
5. **Ledger:** las observaciones B se registran con `qc=UNKNOWN` mientras no haya evaluación. En B3, con
   `INSTRUMENT_QC_PASS` y `provenance` con la clase, por ejemplo `qc-davis.B3.2026-27`. En B0, con `REJECTED` o
   sin registrar.

## 6. Implementación (OBS-03, 30-11-2026)

| Pieza | Fichero | Qué hace |
|---|---|---|
| Conectores | `src/obs_davis.py` | WeatherLink v2 (`/current`) y WeeWX (`gauge-data.txt` de SteelSeries) normalizados a SI. **Sin permiso vigente o sin credenciales, no hay petición** (`INACTIVO`). Respetan el intervalo mínimo del permiso (`ESPERA`) y ponen la atribución en cada observación. Un fallo da `UNKNOWN`, sin la URL (que lleva la clave). WeeWX sin `timeUTC` se rechaza: no se adivina la zona horaria |
| QC por hora | `src/obs_qc.py` · `flags_hourly` | Rango (HR > 100 % se marca, no se recorta), salto, persistencia (T 6 h, HR 24 h), anemómetro helado (12 h), coherencia térmica (Td ≤ T) y duplicado contradictorio |
| Antigüedad | `check_age` | Más de 90 min: DUDOSO. No se muestra como actual, pero un dato viejo no significa calma |
| Duplicados | `dedupe`, `cross_platform_duplicates` | Mismo sello temporal (idéntico: se cuenta uno; distinto: FALLA). Misma estación en dos plataformas (≤ 300 m y ≤ 20 m de desnivel) |
| Representatividad | `representativeness` | Altitud declarada frente al DEM (más de 100 m: DUDOSO, posible coordenada de núcleo). Vecina A a ≤ 25 km, ≤ 300 m y en la **misma posición topográfica**; sin ella, máximo B2 |
| Coherencia espacial | `spatial_bias`, `radiation_bias` | Sesgo nocturno y diurno frente a la vecina A, y mediana del sesgo de máximas en días despejados con viento < 2 m/s |
| Clase | `classify`, `classify_tw` | §4, con motivos auditables. B3 sale siempre `PENDIENTE_REVISION`. `usable_for_learning` solo acepta B3 con revisión **SUPERADA**: hoy, ninguna |

Pendiente: series reales con T y HR (§7 de `OBS-SOLICITUDES.md`), fichas de metadatos en el almacén privado y
la prueba de los conectores con una respuesta real de un operador. Las correspondencias de campos de WeatherLink
son **SUPUESTO** hasta entonces.

## 7. Límites

- Los umbrales del §3 y del §4 son **propuestas**, no calibradas. Se revisan tras la primera temporada evaluada,
  sin reinterpretar evaluaciones anteriores.
- La vecina A cercana no siempre existe a la misma cota ni en la misma posición topográfica. Si no existe, la
  variable no pasa de B2.
- El protocolo no da habilidad a ninguna estación: dice para qué se puede usar cada variable.
