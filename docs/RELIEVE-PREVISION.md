# Previsiones adaptadas al relieve: F3, ventanas de innivación y cimas (EXPERIMENTAL)

**Estado:** implementado en sombra el 15-12-2026. Ningún coeficiente está calibrado con observaciones. No cambia avisos, niveles ni la web. No sustituye a AEMET, Meteocat, el SMA ni Météo-France.

Etiquetas: **OBSERVADO** (medido o leído en una fuente citada), **SUPUESTO** (hipótesis de trabajo), **UNKNOWN** (sin dato; no es cero).

## 1. Qué problema resuelve

El ensemble ECMWF de 0,25° pone varias estaciones en la misma celda: Font-Romeu, Pyrénées 2000, Les Angles y Formiguères comparten celda (superficie a 1.827 m), y también Pas de la Casa, Soldeu y Porté (2.101 m). Con la celda sola, todas reciben la misma nieve. Además, las bases por debajo de la superficie del modelo quedan sin perfil, y el gradiente fijo de las ventanas de innivación no ve el aire templado en altura. (OBSERVADO en las ejecuciones del 14 y el 15-12-2026.)

## 2. Módulos

| # | Módulo | Archivo | Qué hace |
|---|---|---|---|
| 1 | Relieve en F3 | `scripts/f3_prevision10d.py`, `src/relieve_prevision.py`, `scripts/build_relieve_residual.py` | Calcula cada estación en su punto `est_*` y en sus cotas publicadas (base, mitad y techo) además de las fijas. Publica la nieve **bruto**, **A**, **B** y **C** por miembro y hora, con el viento a 700 hPa del propio miembro. **C es la recomendada** |
| 2 | Perfil en las ventanas de innivación | `scripts/nwp_experimental_10d.py` | Interpola T y Td en el perfil 850/700 hPa de cada miembro, como F3, en lugar del gradiente fijo |
| 3 | Viento en cimas de remonte | `src/pirineo_orografia.json` (`cimas`, `cima_de_estacion`), `scripts/ledger_remontes.py` | Añade la probabilidad de viento fuerte en la cima y en la base con su abrigo, y el registro de cierres para calibrar *k* |
| 4 | Cotas bajo la superficie | `relieve_prevision.relleno_determinista` | Rellena los días 0–2 con AROME-France HD (1,3 km) si su superficie está a ≤ 150 m de la cota |
| 5 | Cubeta en el Capcir y glaciación | `cubeta_candidata`, `scripts/contraste_cubeta_capcir.py` | Calcula la cubeta en las bases de Les Angles y Formiguères (EN_CONTRASTE). El relieve se aplica después del filtro de glaciación de F3 |
| 6 | Verificación | `scripts/f3_verificar.py`, `docs/datos/previsiones/20261215T0041Z/` | Congela la emisión y compara bruto, A y B con la nieve observada |

### 2.1 Variantes de nieve (módulo 1)

- **bruto:** el modelo tal cual.
- **A:** `pirineo_orografia.forzamiento().realce`, el realce lineal de Smith y Barstad escalado con la velocidad del viento a 700 hPa. Vale ≥ 1 (solo realza) y tiene un tope de 2.
- **B:** igual que A, salvo en «sombra»: forzamiento < 0,1 mm/h con viento a 700 hPa ≥ 8 m/s. Ahí baja de forma continua desde A (con 0,1 mm/h) hasta **0,7** (con 0 mm/h), sin salto en el umbral (SUPUESTO).
- **C (recomendada):** como B, pero con el forzamiento de Smith–Barstad sobre el **relieve residual**, es decir, el DEM menos la orografía que el ensemble ya resuelve. Detalles en §2.1 bis. No vuelve a contar el relieve que el modelo ya lleva en su precipitación.
- **Diagnóstico `relieve_diagnostico.frac_horas_nieve_A_en_tope`:** fracción de horas-miembro con nieve y A ≥ 1,8. Cerca del tope crece el riesgo de **doble conteo**: el ensemble de 0,25° ya resuelve parte del relieve, y Smith–Barstad se calcula sobre el relieve completo y se aplica multiplicando, cuando en la teoría es un término aditivo.

Se aplican a la precipitación de cada miembro y hora que ya ha pasado el filtro de glaciación (`pirineo_fase`): la nube sin hielo no cuenta como nieve en ninguna variante.

### 2.1 bis Relieve residual, barrera con el nodo y contraste con AROME

`scripts/build_relieve_residual.py` (numpy, scipy y rasterio, fuera del núcleo) calcula, para cada punto y muestra de carretera:
- **`p_oro_residual_mmh[16]`:** Smith–Barstad sobre el DEM (GLO-30 promediado a 0,01°) menos la orografía del ECMWF IFS ENS 0,25°. Esa orografía es la superficie de cada nodo según Open-Meteo, interpolada bilinealmente. El residual va de −553 a +663 m (percentiles 5 y 95, guardados en `relieve_residual.residual_m`). Las barreras cuya recta sale del DEM no se calculan: quedan UNKNOWN, no extrapoladas.
  - Control: con el mismo código sobre el DEM completo, la correlación con `p_oro_mmh` es de 1,000 en 2.096 pares. El método reproduce la tabla existente.
- **`barrera_nodos`:** para cada uno de los 4 nodos vecinos, cuánto sube el relieve en la recta punto–nodo por encima del más alto de los dos extremos. F3 lee el nodo que usó el ensemble (latitud y longitud de la respuesta). Si queda tras una barrera de **≥ 300 m** (SUPUESTO), marca `A_B_no_fiables`.
- **`contraste_arome_d0_2`:** en los días 0–2, el cociente de precipitación AROME entre el punto de la estación y el nodo del ensemble, frente al factor efectivo de A, B y C en el techo. Con días secos o un nodo con < 1 mm sale UNKNOWN. AROME también es un modelo: esto es contraste, no verdad. Si el resumen de una variante es UNKNOWN (menos de la mitad de miembros con factor), su factor también es UNKNOWN; la emisión no se interrumpe.
- **`variante_recomendada`:** C si hay tabla residual y la emisión publica C; si no, B si se publica; si ninguna, UNKNOWN.

**Lectura del 15-12 (emisión `20261215T0840Z`, OBSERVADO en la salida, no verificado).** Mediana a 10 días en el techo:

| Estación | Sin ajuste | B | C | Barrera con el nodo |
|---|---|---|---|---|
| Ordino-Arcalís | 114,3 cm | 164,4 cm | 148,3 cm | 410 m (nodo del Ariège) |
| Les Angles | 41,3 cm | 53,0 cm | 45,4 cm | 248 m |
| Pyrénées 2000 | 40,1 cm | 30,9 cm | 30,9 cm | 0 m |
| Font-Romeu | 40,1 cm | 39,4 cm | 37,6 cm | 0 m |
| Grandvalira (Pas) | 54,5 cm | 67,4 cm | 60,4 cm | 381 m |

- **Ordino-Arcalís:** el realce baja de ×1,44 (B) a ×1,30 (C), pero el nodo sigue en otra vertiente: ninguna variante es fiable allí.
- **Sombra de C:** la decide el **forzamiento completo**, no el residual. Un residual pequeño casi siempre quiere decir «relieve que el modelo ya resuelve», no sotavento. Si se decidiera con el residual, C restaría nieve sin base física: en la versión previa, Font-Romeu salía con 25 cm frente a 35 cm sin ajuste.
- **Contraste con AROME:** el mecanismo está en marcha, pero **aún no ha dado ningún dato** (0 casos). El día 15 es seco y los días 16 y 17 tienen horas sin precipitación en AROME (UNKNOWN). Hará falta un episodio con precipitación dentro de los días 0–2.
- **Barreras:** 6 de 11 estaciones superan los 300 m con su nodo. El umbral es grosero y queda sin calibrar.

### 2.2 Ventanas de innivación con perfil (módulo 2)

Solo IFS ENS, AIFS ENS y GEFS sirven el perfil 850/700 hPa completo en Open-Meteo: GEM solo da 850 hPa y MOGREPS ninguno (OBSERVADO en `docs/datos/sondeos/sondeo-20261215.json`). GEM y MOGREPS quedan **SIN_PERFIL**, e ICON-EU-EPS y AIGEFS **SIN_TW**. Ninguno cuenta como «sin ventana». El método anterior sigue disponible con `--referencia-gradiente-fijo`, solo para comparar.

Diferencia medida en la emisión congelada (`20261215T0840Z/ventanas-innivacion.json`), fracción con ≥ 4 h de Tw ≤ −2 °C:

| Noche | Masella a 1.900 m, perfil | Masella a 1.900 m, gradiente fijo |
|---|---|---|
| 15–16 | 0,02 | 1,00 |
| 16–17 | 0,28 | 1,00 |

**Lectura:** la celda de Masella tiene la superficie a 1.250 m, en el fondo de la Cerdanya. El gradiente fijo proyecta hacia arriba la T a 2 m de esa cubeta y fabrica frío en las pistas. El perfil ve el aire más templado por encima de la inversión.

**Límite:** entre 850 hPa (unos 1.500 m) y 700 hPa (unos 3.000 m) solo hay interpolación lineal. No resuelve la cima de la inversión ni el enfriamiento del aire sobre la ladera, así que en noches despejadas el sesgo esperado en pista es cálido. Open-Meteo sirve 1000, 925, 850, 700 y 600 hPa para IFS ENS, AIFS ENS y GEFS, pero **no 800 ni 750**, y 925 queda bajo la superficie de todos los nodos. El sondeo reproducible está en `scripts/sondeo_fuentes.py`, con evidencia en `docs/datos/sondeos/sondeo-20261215.json`.

### 2.3 Cimas y abrigo (módulo 3)

`scripts/build_abrigo_extra.py` calcula el abrigo por rumbo con el mismo método que la variante V3 de GEO-01 (GLO-30 nativo, UTM 31N, 30 m, 16 rumbos, 20 km). Lo hace para tres cimas de OpenStreetMap (Roc de la Calma, Roc d'Aude y Tossa dels Espiolets) y para todas las muestras de carretera.

Como control, recalcula cinco puntos que ya están en GEO-01. La diferencia media con la tabla publicada es de **0,13°**, con un máximo de 0,84°, de 80 comparaciones (OBSERVADO).

Para Masella y La Molina se usa la Tossa d'Alp; para Pas y Grau Roig, el Port d'Envalira. Arcalís, Pal, Formiguères y Porté quedan sin cima (UNKNOWN).

*k* por clase de abrigo: abrigado 0,6, intermedio 0,8 y expuesto 1,0 (SUPUESTO). `ledger_remontes.py calibrar` lo ajusta cuando hay **≥ 30 registros por clase** de cierres por viento copiados de los partes oficiales. No hay todavía lector automático de partes.

### 2.4 Relleno bajo la superficie (módulo 4)

ICON-D2 no cubre el Pirineo oriental: su dominio es centroeuropeo (SUPUESTO por la documentación de DWD; no comprobado en Open-Meteo). Por eso solo se usa AROME-France HD.

El relleno es determinista y se publica aparte (`relleno_bajo_superficie`), nunca mezclado con las cifras del ensemble. AROME HD cubre unas 42–48 h, y el día en curso incluye horas ya pasadas.

El CPI de cubeta no sirve como relleno: solo corrige la mínima nocturna y no la cota de nieve.

### 2.5 Cubeta del Capcir (módulo 5)

`est_les_angles` y `est_formigueres` llevan `cubeta_candidata`. F3 publica, por noche, la mínima del modelo (`tmin_modelo_p50`) y la de cubeta (`tmin_cubeta_p50_p10`) con estado **EN_CONTRASTE**.

Al descenso de cubeta se le resta la inversión que el miembro ya trae entre la superficie y 850 hPa, para no contarla dos veces. Las bases por debajo de la superficie del modelo, como Les Angles (−187 m), van **ancladas a la superficie del modelo**: se indican `anclada_a_superficie_m` y `dz_base_m`.

`contraste_cubeta_capcir.py` las compara con mínimas observadas, sin usar emisiones posteriores a la noche. Propone pasar un punto a calibrable con ≥ 20 noches y una mejora del error absoluto medio ≥ 0,5 °C (SUPUESTO). Decide el titular.

### 2.6 Verificación (módulo 6)

La emisión del 15-12 a las 08:40 UTC está congelada en `docs/datos/previsiones/20261215T0840Z/`, junto con F3-C y las ventanas de innivación. Las `20261215T0041Z` (PR #153) y `20261215T0053Z` (PR #155) se conservan, hechas con el código de cada fase. `observado-nieve.csv` es la plantilla que hay que rellenar con la nieve natural caída del 15 al 24-12 en cada base y techo. No vale el espesor del parte, que mezcla nieve producida, compactación y fusión.

Si el periodo cubre todos los días publicados, `f3_verificar.py` usa los cuantiles del **total por miembro**; si es un subperiodo, suma los cuantiles diarios, que es una aproximación que sobrestima la dispersión. Calcula para cada variante:

- el error absoluto de la mediana;
- el sesgo;
- un CRPS aproximado con p10/p50/p90;
- el acierto del intervalo p10–p90.

Con menos de 5 filas comunes el veredicto es **INSUFICIENTE**. Una sola emisión no calibra nada.

## 3. Límites

- Smith–Barstad es lineal y estacionario. Usa una humedad por sector fija y un tope de realce de 2. B añade una sombra de 0,7 que no se ha medido.
- El abrigo es geometría del relieve, no viento: no ve la canalización ni el efecto Venturi en los collados.
- La cima de Pas y Grau Roig es el Port d'Envalira (2.408 m), no la cima del dominio (unos 2.600 m).
- AROME y el ensemble no se mezclan: los días 0–2 tienen dos lecturas independientes.
- Probabilidades = fracción de miembros, sin calibrar.

## 4. Revisión independiente (15-12-2026) y estado

Dos agentes NEXUS revisaron el commit fusionado en el PR #153, en solo lectura: `testing-reality-checker` y `meteo-convective-nowcasting-analyst`.

**Arreglado en este cambio:**
- Huecos que se publicaban como 0:
  - F3-C: una vía con más de un 25 % de km sin dato pasa a cota inferior; un tramo con un extremo sin dato cuenta como UNKNOWN; la precipitación y el viento que faltan ya no se toman como 0.
  - F3: los miembros sin viento quedan fuera del día y se publica cuántos se usan.
  - AROME: una hora sin precipitación hace UNKNOWN el día.
- `f3_verificar` usa el total por miembro.
- El contraste de cubeta no usa emisiones hechas ya empezada la noche.
- La cubeta de F3-C exige noches completas y publica los miembros y el estado.
- La fusión no baja la cota por debajo del suelo del perfil.
- B es continua.
- Ventisca: horas seguidas, T ≤ −2 °C y nieve seca.
- Escarcha por saturación sobre hielo.
- La cubeta descuenta la inversión que ya trae el modelo.
- Mobilitat: la fase verd no es evento.
- Cifras de la documentación con artefacto congelado.

**Hecho en una segunda fase:**
- Variante C sobre el relieve residual.
- Marca `A_B_no_fiables` con nodo tras barrera.
- Contraste con AROME en los días 0–2.
- Rehielo con nubosidad (F3-C).
- Sondeo de niveles de presión con evidencia: no hay 800 ni 750 hPa.

**Pendiente:** calibrar k, la sombra, el umbral de barrera, la ventisca, el rehielo y la niebla. Hace falta acumular observaciones en los ledgers (`ledger_remontes.py`, `ledger_carreteras.py`, `observado-nieve.csv`). Ninguno se ejecuta solo: necesita un programador externo y almacenamiento persistente.

**Tercera revisión (fase 2, `testing-reality-checker`):**
- **Arreglado:**
  - Ningún miembro sin factor de relieve en una hora con nieve cuenta ya como 0 o como ×1 en A, B o C: queda fuera, y se publica `miembros_relieve_*`.
  - El bloque `viento` de F3 ya no trata un hueco como calma.
  - La sombra de C la decide el forzamiento completo.
  - En F3-C, el rehielo sin nubosidad conocida es UNKNOWN.
  - Las barreras fuera del DEM no se calculan.
  - El rango del residual queda guardado.
- **Señalado y aceptado:** el control r = 1,000 solo prueba que el código reproduce la tabla existente, no que el residual sea correcto. La correlación entre el forzamiento completo y el residual es de 0,64.
