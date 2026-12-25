# ALICE-54 · Lluvia por satélite, ERA5-Land y estación

Estado a 25 de diciembre de 2026. **Investigación experimental**: no es un aviso, no valida ningún producto y no entrega un
forzamiento hidrológico certificado. Continúa ALICE-48 a 53 y [ALICE-37](ALICE-37-SIMULACION-Y-UA06.md).

## Estado de las prioridades

| | Acción | Estado |
|---|---|---|
| P0 | Tercera celda, la de AEMET | Hecho: centro 1,45 E 39,05 N |
| P0 | Extender al 24-09 a 14-10-2025 | Hecho: 1.008 de 1.008 intervalos por celda, en Early y en Late |
| P0 | Intervalo Early ausente (12-10, 18:00 UTC) | Hecho, igual que los otros 19 días: 0–0,16 mm/h el día 12 |
| P0 | IMERG Late | Hecho: 1.008 recortes nativos |
| P1 | IMERG frente a ERA5-Land | Hecho con Early y Late |
| P1 | Preacondicionamiento por Ex-Gabrielle | Estimado con ERA5-Land y SMAP L4; SMAP L3 no mide en Ibiza |
| P1 | Regeneración convectiva con FCI y LI | Primera reconstrucción con imágenes públicas. **Faltan** los datos nativos |
| P2 | Forzamientos a ANUGA–SWMM | **No procede aún:** ningún producto de lluvia supera el contraste |

## Datos

- **IMERG Early V07**, servicio GIS público de NASA GES DISC, 0,1° y 30 min. Es una lectura del servicio, no del HDF5 nativo.
- Al servicio GIS le falta el intervalo de las 18:00 UTC todos los días del 25-09 al 14-10. Se recuperó con recortes nativos.
- **IMERG Late V07B** y esos 20 intervalos: recortes de NASA Harmony de las mismas tres celdas, sin reproyectar. Sus tiempos
  confirman que cada marca es el **inicio** del intervalo. `scripts/alice54_imerg_nativo.py`, `docs/datos/alice54/imerg-late.json`.
- **ERA5-Land**, nodo 39,0 N 1,5 E. Los GRIB coinciden con las huellas SHA-256 de ALICE-06. No comparte celda con IMERG.
- **Estación B908X**: 1° 29′ 33″ E, 39° 3′ 22″ N, según la ficha de AEMET citada por el buscador. La serie horaria es una
  transcripción secundaria.
- Serie y huellas en `docs/datos/alice54/imerg-early.json`; programa en `scripts/alice54_imerg.py`.

## El huso horario de la estación

Las horas publicadas de B908X encajan con **hora local (UTC+2), marcando el final de la hora**. Tres indicios:

1. **Totales diarios.** Pasada a días UTC, la serie da 65,2 mm el sábado 11 y 70,2 mm el domingo 12: justo las cifras que la
   prensa atribuye a AEMET. Con las etiquetas sin convertir salen 68,8 mm el sábado, y con una hora de desfase, 67,2. Que
   AEMET cierre el día a las 00 UTC es un SUPUESTO.
2. **Rayos.** Las horas de lluvia fuerte coinciden con las de rayos sobre la estación solo con UTC+2.
3. **IMERG Early.** Su correlación horaria del 10 al 12 de octubre es 0,77 con +2 h y no pasa de 0,30 con otro desfase. Por
   sí sola no basta: sin la hora de 57,4 mm baja a 0,37, y con solo el 10 y el 11 gana +1 h. Con Late, en Alice, empatan
   +1 h (0,60) y +2 h (0,58).

Es una inferencia bien apoyada, no un metadato de AEMET. La hora de 57,4 mm sería de 08:00 a 09:00 locales del día 12.

## Contraste

Mismas 70 horas en todos los productos, ya alineadas:

| Periodo | Estación | Early, celda estación | Late, celda estación | ERA5-Land | Early, cuenca | Late, cuenca |
|---|---|---|---|---|---|---|
| 29-09 a 01-10 | 70,6 mm | 49,4 | 68,0 | 32,8 | 48,5 | 55,5 |
| 10 a 12-10 | 165,8 mm | 64,0 | 38,8 | 38,1 | 57,7 | 58,6 |
| Máximo en una hora, Alice | 57,4 mm | 17,3 | 6,2 | 3,2 | 12,0 | 8,1 |

- **Late mejora Gabrielle y empeora Alice** en la celda de la estación: recoge un 96 % y un 23 %. Early, un 70 % y un 39 %.
- **Ninguno reproduce la hora de 57,4 mm.** En ella Early da 17,3 mm (30 %) y Late 5,2 (9 %). El máximo de Late y los de la
  cuenca son del día 11.
- **La estación está a unos 650 m del borde de su celda.** Con la vecina del este, Alice daría 60 mm (Early) y 37 (Late), y
  Gabrielle 47 y 55: Late bajaría del 96 al 78 %.
- **ERA5-Land no reproduce la tormenta:** un 23 % del total, y el día 12 sitúa su máximo unas 5 h tarde.
- Una celda de 0,1° promedia casi 100 km² y la estación es un punto: parte de la diferencia es de escala. No se puede
  separar aquí del error del satélite.
- **No se sabe si en la cuenca llovió más o menos que en la estación:** en Alice, Early da un 10 % menos y Late un 51 % más.
- El 9 de octubre IMERG da 20–25 mm en la celda de la estación. Apoya los 17,2 mm que ALICE-37 suponía para ese día.
- **IMERG Final** solo llega al 30-09. Ese día, alineado con la estación (69,2 mm), da 66,0 mm con 23 de 24 h, frente a 47,2
  de Early. No hay Final para Alice.

## Preacondicionamiento por Ex-Gabrielle

| ERA5-Land, 39,0 N 1,5 E | Agua en 0–28 cm |
|---|---|
| Antes de Gabrielle (29-09, 00 UTC) | 42 mm |
| Después (01-10) | 71 mm |
| Víspera de Alice (09-10) | 58 mm |
| Antes de la hora máxima (12-10, 00 UTC) | 86 mm |

Quedaba algo más de la mitad del agua ganada con Gabrielle: unos **16 mm**. ERA5-Land recibió solo 30 mm de los 69,2 de la
estación; si la retención fuera proporcional serían unos 38 mm (SUPUESTO).

En el cálculo de referencia de ALICE-37, sumar 16–38 mm de lluvia previa:

- sube el caudal máximo del torrente un 6–12 %, de 13,8–14,4 a 14,6–16,2 m³/s;
- sube el volumen un 16–35 %.

Son cifras con el umbral central de 30,8 mm. Con 20–50 mm, el pico sube un 3–22 % y el volumen un 12–50 %. En este cálculo es un
efecto secundario: con 95,6 mm caídos el 10 y el 11, el suelo ya estaba mojado. El umbral de 30,8 mm puede
incluir una humedad media, así que sumarla podría contarla dos veces. Casi todos los casos quedan en el rango de 3–18 m³/s;
el extremo llega a 18,6. El agua retenida tampoco equivale a lluvia del mismo episodio: es una aproximación.

## La tormenta vista por satélite

Imágenes del visor público de EUMETSAT: rayos (LI, cada 5 min) y temperatura de nubes (FCI, cada 10 min). Los valores se
leen de la escala de color y son aproximados. Cada valor de rayos es cuántos destellos cubren un píxel en 5 min; el color más
intenso equivale a unos 18 o más. La temperatura satura en −80 °C. Programa `scripts/alice54_tormenta.py`; serie en
`docs/datos/alice54/tormenta.json`. Las imágenes no se incluyen aquí.

**12 de octubre, hora local (UTC+2). Distancias a Portinatx:**

| Hora | Observado o calculado |
|---|---|
| 06:00–07:20 | Actividad eléctrica al oeste, a 30–50 km, sobre el mar |
| 07:20–07:30 | Dos núcleos separados, al suroeste y al norte; a las 07:35 aparecen unidos |
| 07:35–09:45 | Algún píxel con 10 o más destellos a menos de 15 km **sin interrupción**. Desde las 09:15 son pocos, a 11–15 km |
| 07:30–08:00 | Llega el borde de una nube que ya era muy fría: la mediana a menos de 15 km pasa de −16 a −75 °C |
| 08:00–09:00 | Centro de la actividad a 6–18 km, del noroeste al suroeste. Es la hora de los 57,4 mm en la estación |
| 09:00–10:40 | El centro deriva al sur de la isla, a 15–30 km, con un repunte de 10:15 a 10:40 |
| 11:00 | Sin rayos a menos de 15 km |

El centro es la media de todos los píxeles con 10 o más destellos a menos de 60 km, no el seguimiento de una célula.

A menos de 120 km, la nube por debajo de −50 °C pasa de unos 17.000 a 26.000 km². Buena parte es nube que entra desde el oeste:
la mancha completa crece solo un 16 %, y la parte bajo −70 °C se reduce desde las 10:10.

**11 de octubre:** otra tormenta dejó núcleos cerca de 16:20 a 18:40 locales, primero al sur y luego al norte. Coincide con los
43,6 mm que midió la estación de 17:00 a 19:00.

**Interpretación (SUPUESTO):** actividad intensa durante más de dos horas, con un centro que se mueve a unos 11 km/h, bajo una
nube que se extiende hacia el este. Es **compatible con regeneración**, pero también con varias células que se unen o con una
tormenta que avanza despacio. Para distinguirlo hacen falta el viento en altura, el radar o los destellos individuales.

- No se sabe por qué IMERG se queda corto. Early sitúa su máximo en la misma hora que la estación; Late, no.
- De 07:35 a 08:00 hay rayos muy intensos cerca de la estación, pero la serie da 0 mm. La fuente puede mostrar
  como 0 una hora ausente, pero el total del día coincide con el de AEMET, así que probablemente es un cero real (SUPUESTO).
- La lluvia estimada H60B da unos 37 mm el día 12 (31–44) y 15 mm la tarde del 11 (12–17), también por debajo de la
  estación. Es una lectura manual a menos de 8 km de Portinatx, no reproducible con el programa.
- Las nubes aparecen desplazadas 10–15 km por el ángulo de visión (paralaje). No se ha corregido.

**Datos nativos.** El catálogo de EUMETSAT tiene los destellos (LFL, unos 0,1 MB cada 10 min) y las imágenes FCI (1 GB cada
10 min) de esas horas. Descargarlos exige cuenta.

### SMAP

Recortes de NASA Harmony en la rejilla original de 9 km (`scripts/alice54_smap.py`, `docs/datos/alice54/smap.json`).

- **SMAP L3, el que mide, no tiene ningún valor de humedad en Ibiza.** Observó la isla en 20 pases de 10 días, pero el
  producto asigna al menos un 53 % de agua a todas las celdas, incluso en el centro de la isla. La causa probable es que el
  sensor ve una zona mucho mayor que 9 km (SUPUESTO). Tampoco observó la isla los días 9, 11 y 12 de octubre.
- **SMAP L4 es un modelo que asimila observaciones de satélite**, con su propia lluvia. No se ha comprobado si asimiló
  alguna en la isla, así que no cuenta como confirmación independiente. En la celda de Portinatx, de 0 a 100 cm:

| | Humedad | Agua respecto al 28-09 |
|---|---|---|
| 28-09, fin del día | 0,179 | — |
| 30-09, tras Gabrielle (66 mm de lluvia) | 0,230 | +51 mm |
| 08-10, víspera de Alice | 0,217 | **+38 mm** |

Se parece al valor alto supuesto antes, pero **no lo confirma**: son dos modelos con lluvias distintas (66 y 33 mm) que retienen
una fracción parecida, algo más de la mitad. Además, los 38 mm suponen un metro de suelo; en suelo calcáreo fino pueden ser
bastantes menos (UNKNOWN).

**SMAP L4 se pierde la tormenta principal:** 0,7 mm entre las 06 y las 12 UTC del día 12. No sirve para simularla.

## Lluvia por fases para el experimento factorial (ALICE-60)

Milímetros en la cuenca, o en la celda de Portinatx para SMAP L4. Fases en UTC, según el preregistro de ALICE-60:

| Producto | G: 29-09 a 01-10 | A: 09-10 a 12-10 06 h | M: 12-10, 06 a 11 h |
|---|---|---|---|
| IMERG Early | 48,4 | 43,6 | 27,3 |
| IMERG Late | 55,2 | 56,2 | 21,3 |
| SMAP L4 | 66,4 | 74,5 | 0,7 |

En SMAP L4 la fase M va de 06 a 12 h. La fase M solo se conoce por la estación de Sant Joan (70 mm). No se fijó un umbral de aceptación de
antemano, pero el mejor producto recoge un 39 % de Alice y no hay lluvia medida en la cuenca. Ninguno cumple la condición de «forzamiento validado
de forma independiente» del preregistro.

## Límites

- Un agente independiente recalculó las series y los contrastes (25-12-2026), obligó a corregir el argumento del huso, la
  lectura de la nube, la escala de rayos y varias explicaciones. Estas correcciones no se han vuelto a verificar. No hay
  validación externa ni de campo.
- Solo hay una estación, con datos no originales, y no está en la cuenca.
- No hay lluvia validada para la cuenca: los hidrogramas de ALICE-37 siguen dependiendo de la estación de Sant Joan.
