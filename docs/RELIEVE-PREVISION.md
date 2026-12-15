# Previsiones adaptadas al relieve: F3, ventanas de innivación y cimas (EXPERIMENTAL)

**Estado:** implementado en sombra el 15-12-2026. Ningún coeficiente está calibrado con observaciones. No cambia avisos, niveles ni la web. No sustituye a AEMET, Meteocat, el SMA ni Météo-France.

Etiquetas: **OBSERVADO** (medido o leído en una fuente citada), **SUPUESTO** (hipótesis de trabajo), **UNKNOWN** (sin dato; no es cero).

## 1. Qué problema resuelve

El ensemble ECMWF de 0,25° pone varias estaciones en la misma celda: Font-Romeu, Pyrénées 2000, Les Angles y Formiguères comparten celda (superficie a 1.827 m), y también Pas de la Casa, Soldeu y Porté (2.101 m). Con la celda sola, todas reciben la misma nieve. Además, las bases por debajo de la superficie del modelo quedan sin perfil, y el gradiente fijo de las ventanas de innivación no ve el aire templado en altura. (OBSERVADO en las ejecuciones del 14 y el 15-12-2026.)

## 2. Módulos

| # | Módulo | Archivo | Qué hace |
|---|---|---|---|
| 1 | Relieve en F3 | `scripts/f3_prevision10d.py`, `src/relieve_prevision.py` | Calcula cada estación en su punto `est_*` y en sus cotas publicadas (base, mitad y techo) además de las fijas. Publica la nieve **bruto**, **A** y **B** por miembro y hora, con el viento a 700 hPa del propio miembro |
| 2 | Perfil en las ventanas de innivación | `scripts/nwp_experimental_10d.py` | Interpola T y Td en el perfil 850/700 hPa de cada miembro, como F3, en lugar del gradiente fijo |
| 3 | Viento en cimas de remonte | `src/pirineo_orografia.json` (`cimas`, `cima_de_estacion`), `scripts/ledger_remontes.py` | Añade la probabilidad de viento fuerte en la cima y en la base con su abrigo, y el registro de cierres para calibrar *k* |
| 4 | Cotas bajo la superficie | `relieve_prevision.relleno_determinista` | Rellena los días 0–2 con AROME-France HD (1,3 km) si su superficie está a ≤ 150 m de la cota |
| 5 | Cubeta en el Capcir y glaciación | `cubeta_candidata`, `scripts/contraste_cubeta_capcir.py` | Calcula la cubeta en las bases de Les Angles y Formiguères (EN_CONTRASTE). El relieve se aplica después del filtro de glaciación de F3 |
| 6 | Verificación | `scripts/f3_verificar.py`, `docs/datos/previsiones/20261215T0041Z/` | Congela la emisión y compara bruto, A y B con la nieve observada |

### 2.1 Variantes de nieve (módulo 1)

- **bruto:** el modelo tal cual.
- **A:** `pirineo_orografia.forzamiento().realce`, el realce lineal de Smith y Barstad escalado con la velocidad del viento a 700 hPa. Vale ≥ 1 (solo realza) y tiene un tope de 2.
- **B:** igual que A, salvo en «sombra»: forzamiento < 0,1 mm/h con viento a 700 hPa ≥ 8 m/s. Entonces vale **0,7** (SUPUESTO).

Se aplican a la precipitación de cada miembro y hora que ya ha pasado el filtro de glaciación (`pirineo_fase`): la nube sin hielo no cuenta como nieve en ninguna variante.

**Lectura del 15-12 (OBSERVADO en la salida, no verificado):** Les Angles sube y Pyrénées 2000 baja, aunque comparten celda (mediana a 10 días en el techo: Les Angles 37 → 47 cm con B; Pyrénées 2000 35 → 29 cm). Ordino-Arcalís casi duplica en A y B (98 → 144 cm). Es el tope del realce con flujo del noroeste intenso, y es la cifra que más necesita verificación.

### 2.2 Ventanas de innivación con perfil (módulo 2)

Solo IFS ENS, AIFS ENS y GEFS sirven el perfil 850/700 hPa completo en Open-Meteo (OBSERVADO el 15-12-2026). GEM y MOGREPS quedan **SIN_PERFIL**, e ICON-EU-EPS y AIGEFS **SIN_TW**. Ninguno cuenta como «sin ventana». El método anterior sigue disponible con `--referencia-gradiente-fijo`, solo para comparar.

Diferencia medida el 15-12, fracción con ≥ 4 h de Tw ≤ −2 °C:

| Noche | Masella a 1.900 m, perfil | Masella a 1.900 m, gradiente fijo |
|---|---|---|
| 15–16 | 0,07 | 0,99 |
| 16–17 | 0,30 | 0,99 |

Con gradiente fijo, la ventana sale en casi todos los miembros con aire templado en altura. Esa diferencia es la que justifica el cambio.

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

`contraste_cubeta_capcir.py` las compara con mínimas observadas, sin usar emisiones posteriores a la noche. Propone pasar un punto a calibrable con ≥ 20 noches y una mejora del error absoluto medio ≥ 0,5 °C (SUPUESTO). Decide el titular.

### 2.6 Verificación (módulo 6)

La emisión del 15-12 a las 00:41 UTC está congelada en `docs/datos/previsiones/20261215T0041Z/`. `observado-nieve.csv` es la plantilla que hay que rellenar con la nieve natural caída del 15 al 24-12 en cada base y techo. No vale el espesor del parte, que mezcla nieve producida, compactación y fusión.

`f3_verificar.py` calcula para cada variante:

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
