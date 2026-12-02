# VI-D2 · Física atmosférica: microclima y bulbo húmedo — informe de revisión independiente

Revisor: subagente Ante/NEXUS (solo lectura). Checkout: `/home/claude/wt-ante` @ `6c473aa` (main). Fecha: 2026-12-02.
Experimental, en sombra. Nada de esto es un aviso ni una recomendación de producción.

## 1. Perfiles y hashes

| Perfil | Ruta | SHA-256 medido | Esperado (16) | Estado |
|---|---|---|---|---|
| meteo-convective-nowcasting-analyst | /tmp/ante/gis/meteo-convective-nowcasting-analyst.md | 945d268893d2a24f3434… | 945d268893d2a24f | coincide |
| specialized-model-qa | /tmp/ante/specialized/specialized-model-qa.md | effef0d607e8955ff846… | effef0d607e8955f | coincide |

Evidencias del paquete (`sha256sum`, 16 primeros): `scripts/geo05_microclima.py` 610041ca8f151da8 ✓ · `tests/test_geo05_microclima.py` 4b35d611bef913bf ✓ · `lab/v07/innivacion.js` 69d6d25e9d8c6092 ✓ · `docs/SNOWMAKING-INTELLIGENCE.md` c9b13404261d70e5 ✓ · `docs/GEO05-FORENSE-NOV2026.md` c77ac762ffac8413 ✓ · `src/weather_core.py` 615d09c7bf08cbe3 ✓. Ese último es el hash del **fichero entero**, no de la función, aunque el paquete lo rotula `weather_core.py:wet_bulb_psychro` (`scripts/ante_paquetes.py:51` recorta el «:símbolo»). Ver D2-12.

## 2. Comandos ejecutados y resultado real

1. `python -m unittest tests.test_geo05_microclima -v` → **5 pruebas, OK** (0,000 s). Son sintéticas. No ejercitan `series_activo` ni `construir`.
2. Contraste numérico de Tw (`/tmp/d2chk/tw.py`, fuera del repo). Se comparó `wet_bulb_psychro` con:
   - una iteración entálpica independiente, cp(T−Tw) = Lv·(ws(Tw)−w), sobre agua y sobre hielo;
   - Stull 2011, como referencia de contexto: fórmula empírica a ~1013 hPa.
   Se usaron 10 casos fríos (T −6…+3 °C, Td −20…−1 °C) a 800, 766 (2.300 m) y 825 hPa (1.700 m):
   - **psicrométrica − entálpica (agua): de 0,00 a 0,09 °C**. Máximo en el caso más seco (T 0,5 / Td −20).
   - Sobre hielo la entálpica difiere hasta ~0,25 °C (p. ej. T −5 / Td −6: −5,37 frente a −5,13).
   - Stull se desvía de −0,43 a +0,9 °C a esas presiones. Esto confirma que no debe usarse en montaña, como ya dice el docstring.
3. Sensibilidades (`/tmp/d2chk/mag.py`):
   - Mezcla de constantes de Magnus (17,62/243,12 en `td_desde_hr` frente a 17,67/243,5 en la psicrométrica): |ΔTw| máx 0,004 °C.
   - Presión estándar frente a una presión anticiclónica +12 hPa a 2.300 m: ΔTw 0,03 °C.
   - `sol_bajo` el 28-nov a 42,3 N: noche entre las 17 y las 07 UTC, coherente.
   - Sectores con `sx_UNKNOWN`: viento de 50° a 130° (todo el componente E).
   - Enfriamiento máximo con el TPI mínimo de los datos (−133,5 m) y a = 2: 2,67 °C.
4. `lab/v07/datos/innivacion.json` (emitido 2026-12-01T15:09Z, 624 activos × 96 h, 4 modelos OK). Proporción de horas `bajo_superficie_modelo`, con y sin `+sx_UNKNOWN`:
   - **meteofrance_seamless 49,1 %** (41,4 + 7,7)
   - **icon_seamless 55,0 %** (46,4 + 8,6)
   - **gfs_seamless 18,9 %** (17,7 + 1,2)
   - **ecmwf_ifs025 7,4 %**
   - Además, `sin_perfil` en meteofrance: 2,1 % (las 2 últimas horas).
   Por estación, Masella tiene 42 % en AROME y 0 % en ICON; Grandvalira, 50 % en AROME, 60 % en ICON, 21 % en GFS y 8 % en ECMWF.
   La cota de los activos va de 1.739 a 2.548 m: **no hay activos en fondo de valle** (ni Das ni Puigcerdà). La celda (42,56; 1,64) agrupa 262 cañones entre 1.740 y 2.548 m (808 m) con una sola superficie de modelo. Banda Tw máx−mín: mediana 2,6–2,8 °C, p90 4,0–4,3 °C.
5. Sondeo de Open-Meteo (`elevation=nan`, punto 42,32/1,88, junto a la celda de la Tosa), solo lectura y sin datos personales:
   - `meteofrance_seamless` devuelve elevation **2.187 m**, igual que `meteofrance_arome_france_hd`. El HD no sirve niveles de presión (96/96 nulos a 850 hPa) y su T2m es nula en 49 de 96 h.
   - ecmwf_ifs025: 1.201 m (punto de rejilla 42,25/2,0). gfs_seamless: 1.505 m.
   - icon_seamless: **no comprobado**, por el límite diario de la API. `icon_d2` responde «no data for this location».

## 3. Hallazgos

| ID | Sev. | Hallazgo | Evidencia | Estado | Recomendación | Esf. |
|---|---|---|---|---|---|---|
| D2-01 | P1 | Ancla de superficie incoherente en los modelos *seamless*. `z_sup = loc["elevation"]` es un único valor, el de AROME HD (2.187 m en la celda Tosa). Pero T2m pasa a otro componente (AROME France/ARPEGE) cuando AROME HD se acaba (~47 h), y los niveles de presión nunca vienen de AROME HD. El punto «2 m» queda a una altura que no es la del modelo que lo produjo: posible salto de T en mitad del horizonte y una inversión «fabricada» o borrada. | `geo05_microclima.py:173,178`; sondeo §2.5 | Elevación y disponibilidad OBSERVADO; magnitud SUPUESTO/UNKNOWN (orografía ARPEGE/ICON-EU no consultada) | Pedir cada componente por separado (`meteofrance_arome_france_hd`, `meteofrance_arpege_europe`, `icon_eu`…) con su elevación, o marcar el cambio de componente y no interpolar a través de él. | M |
| D2-02 | P1 | El 2 m del modelo se trata como un nivel de aire libre. La interpolación lineal entre (z_sup+2, T2m) y 850–700 hPa reparte por cientos de metros la inversión superficial nocturna del modelo, que en realidad sigue el terreno. En noches despejadas, los activos por encima de la superficie del modelo reciben un sesgo frío. Es el mismo signo del fallo forense del 28–29-nov (cima prevista favorable y observada templada). | `geo05_microclima.py:66-73,82-85`; `GEO05-FORENSE-NOV2026.md:38-43` | Mecanismo OBSERVADO en el código; signo y magnitud SUPUESTO | Escenario alternativo: perfil solo con niveles de presión para z > z_sup + ~150 m, o anclaje 2 m sobre el terreno del activo. Reportar ambos en la banda. | M |
| D2-03 | P1 | **No está demostrado que el método resuelva la inversión del 28–29-nov.** En la cota alta, solo la resolvería si los niveles 750/700 hPa del modelo tenían la capa cálida, y eso es UNKNOWN: Previous Runs no sirve niveles y no hay perfiles archivados. En el fondo no puede. Das (1.097 m) queda por debajo de cualquier superficie de modelo y no hay activos allí. El TPI de 1 km no capta una cubeta de escala de cuenca (≥10 km): en un llano amplio el TPI ≈ 0 y no activa el enfriamiento. | `GEO05-FORENSE:54`; cotas 1.739–2.548 m en el JSON; `geo05_microclima.py:98-102` | OBSERVADO (falta de verificación); incapacidad en el fondo SUPUESTO con base física | Antes de afirmar que E3 corrige la inversión, reconstruir el 28–29 con perfiles de presión archivados (Historical Forecast API o captura NWP) en la Tosa (XEMA ZD). Añadir un indicador de cubeta de escala de cuenca (p. ej. T2m del valle frente a T850, o TPI 5–10 km). | M |
| D2-04 | P1 | La agregación en celdas de 0,04° anula la ventaja de la alta resolución. Un perfil y una superficie por celda; una celda abarca 808 m de cota. Por eso AROME e ICON marcan `bajo_superficie` en ~50–55 % de las horas: en esas horas se usa T2m sin ajuste vertical, que es justo el «gradiente cero». El doc lo atribuye a «fondos de valle», pero el activo más bajo está a 1.739 m. | `geo05_microclima.py:47,146-151`; §2.4; `SNOWMAKING-INTELLIGENCE.md:108` | OBSERVADO | Pedir el perfil por activo o en una celda menor (~0,01°), o como mínimo publicar el % `bajo_superficie` por estación y modelo junto a Tw. Corregir la explicación del doc. | S–M |
| D2-05 | P2 | La «mediana» de 4 modelos es la mediana superior (`neutros[len//2]` = 3.º de 4, y con 2 modelos el máximo). Sesgo cálido sistemático en Tw central y en las ventanas. | `geo05_microclima.py:223,226-228` | OBSERVADO (magnitud UNKNOWN: el JSON no guarda Tw por modelo) | Media de los dos centrales o declarar «mediana superior». Guardar Tw por modelo. | S |
| D2-06 | P2 | Banda asimétrica: el microclima solo enfría. No hay escenario cálido de cinturón térmico ni de ladera ventilada, que es el error observado en las cimas el 28–29. El máximo de la banda es solo la dispersión de los modelos. | `geo05_microclima.py:98-102,222-225` | OBSERVADO | Añadir un escenario cálido para TPI > 0 en noches de inversión probable, o declarar la asimetría en las advertencias. | S |
| D2-07 | P2 | Psicrometría: correcta. Coincide con una iteración entálpica independiente en ≤ 0,09 °C. Usa el bulbo sobre agua, aunque Tw < 0; la variante sobre hielo difiere hasta ~0,25 °C cerca de los umbrales −2/−4. Las constantes Magnus mezcladas y la presión estándar son despreciables (0,004 y 0,03 °C). | `weather_core.py:29-45`; §2.2–2.3 | OBSERVADO | Declarar «Tw sobre agua (convención psicrométrica)» en las advertencias. No requiere cambio de código. | S |
| D2-08 | P2 | Td interpolado linealmente entre niveles separados ~500 m. En una capa de subsidencia seca puede sobrestimar Td a media altura y, por tanto, sobrestimar Tw. | `geo05_microclima.py:85` | SUPUESTO | Interpolar la razón de mezcla o la Td en log-p; documentarlo. | S |
| D2-09 | P2 | Factor de viento: heurística declarada. El sector E (50–130°), relevante en Levante, siempre da `sx_UNKNOWN`, y su peso es 4–12 % de horas en los modelos de alta resolución. El viento solo modula el enfriamiento, no Tw directamente. | `geo05_microclima.py:46,89-95`; §2.3–2.4 | OBSERVADO | Añadir Sx para E/SE en E2, o mantener UNKNOWN y explicarlo en la UI. | S |
| D2-10 | P2 | Si falta `elevation`, `perfil` arranca en 850 hPa y `en_cota` marca como `bajo_superficie_modelo` lo que en realidad es «bajo el perfil». | `geo05_microclima.py:68,80-81` | OBSERVADO (no se da en el JSON actual) | Marca distinta `bajo_perfil`. Prueba. | S |
| D2-11 | P2 | Las pruebas no cubren `series_activo`/`construir`: mediana, recuento de marcas, Td ≤ T, Tw con microclima. Las marcas solo se cuentan en el escenario neutro. La UI las muestra como claves crudas, sin explicar. | `tests/test_geo05_microclima.py`; `geo05_microclima.py:213-217`; `innivacion.js:105` | OBSERVADO | Prueba de integración con un `loc` sintético. Rotular las marcas en español claro. | S |
| D2-12 | P2 | El paquete rotula el hash como `weather_core.py:wet_bulb_psychro`, pero es el hash del fichero completo. | `docs/ante/paquetes/VI-D2.md:31`; `scripts/ante_paquetes.py:51` | OBSERVADO | Rotular «fichero completo» o hashear el símbolo. | S |

Criterios cumplidos (OBSERVADO):
- Las clases de Tw están declaradas sin calibrar en el docstring (`:20-21`), en el JSON (`advertencias`, `:245`), en el doc (§4 y §8) y en la UI (`innivacion.js:6,121`, que muestra las advertencias).
- `bajo_superficie_modelo` se marca y se cuenta por modelo y activo (`marcas_horas`).
- Una inversión resuelta por el modelo entre los puntos del perfil se conserva: prueba `test_profile_keeps_inversion` y lectura de `en_cota`.

## 4. No comprobado

- Si los niveles 850–700 hPa de algún modelo tenían la capa cálida del 28–29-nov. Sin perfiles archivados es **UNKNOWN**: es la prueba decisiva.
- Elevación y cambio de componente de `icon_seamless` y orografía de ARPEGE: la API devolvió límite diario.
- Magnitud del sesgo de la mediana superior: no hay Tw por modelo en el JSON.
- Ninguna verificación de Tw ni de T del perfil contra estaciones. Ninguna habilidad predictiva. Ninguna producción observada.
- Calibración de a ∈ {0, 1, 2} °C/100 m de TPI y del coeficiente 0,03/° de Sx: heurísticas sin datos.
- No ejecuté el selftest completo ni el CI. Este encargo era solo de lectura.

## 5. Veredicto

**ACEPTA CON RESERVAS.**
- Se cumplen formalmente los tres criterios del paquete: las inversiones del modelo se conservan, `bajo_superficie` se marca y se cuenta, y las clases están declaradas sin calibrar.
- La psicrometría a la presión de la cota es correcta (≤ 0,1 °C frente a una referencia independiente).
- Reservas P1:
  - El ancla de 2 m es incoherente en los *seamless* (D2-01).
  - La inversión superficial se interpola como si fuera aire libre (D2-02).
  - La agregación de 0,04° hace que ~50 % de las horas de AROME e ICON sean gradiente cero (D2-04).
  - **No hay evidencia de que E3 resolviera el 28–29-nov.** Estructuralmente no puede en el fondo de cuenca (D2-03).
- Mientras no se reconstruya ese caso con perfiles archivados, la mejora frente al gradiente fijo es una **hipótesis**, no una capacidad medida.
