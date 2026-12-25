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

Las horas publicadas de B908X encajan con **hora local (UTC+2), marcando el final de la hora**. Con IMERG en su celda, la
correlación horaria del 10 al 12 de octubre es 0,77 con ese desfase y no pasa de 0,30 con ningún otro entre −3 y +4 h. El
29-09 a 01-10, por separado, también da el máximo con el mismo desfase (0,63). Late da el
mismo desfase con menos claridad (0,43 frente a 0,35 como mucho). Es una inferencia sólida, no un metadato de AEMET. La hora de 57,4 mm sería de 08:00 a 09:00 locales del día 12.

## Contraste

Mismas 70 horas en todos los productos, ya alineadas:

| Periodo | Estación | Early, celda estación | Late, celda estación | ERA5-Land | Early, cuenca | Late, cuenca |
|---|---|---|---|---|---|---|
| 29-09 a 01-10 | 70,6 mm | 49,4 | 68,0 | 32,8 | 48,5 | 55,5 |
| 10 a 12-10 | 165,8 mm | 64,0 | 38,8 | 38,1 | 57,7 | 58,6 |
| Máximo en una hora, Alice | 57,4 mm | 17,3 | 6,2 | 3,2 | 12,0 | 8,1 |

- **Late mejora Gabrielle y empeora Alice** en la celda de la estación: recoge un 96 % y un 23 %. Early, un 70 % y un 39 %.
- **Ninguno reproduce la hora de 57,4 mm.** Early llega al 30 %; Late, al 11 %.
- **ERA5-Land no reproduce la tormenta:** un 23 % del total, y el día 12 sitúa su máximo unas 5 h tarde.
- Una celda de 0,1° promedia casi 100 km² y la estación es un punto: parte de la diferencia es de escala. No se puede
  separar aquí del error del satélite.
- **No se sabe si en la cuenca llovió más o menos que en la estación:** en Alice, Early da un 10 % menos y Late un 51 % más.
- El 9 de octubre IMERG da 20–25 mm en la celda de la estación. Apoya los 17,2 mm que ALICE-37 suponía para ese día.
- **IMERG Final** solo llega al 30-09. Ese día da 64,1 mm en la celda de la estación (23 de 24 h), frente a 46,8 de Early y
  69,2 de la estación en día local. En ese caso Early se quedó corto y Final corrigió. No hay Final para Alice.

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

Es un efecto real pero secundario: con 95,6 mm caídos el 10 y el 11, el suelo ya estaba mojado. El umbral de 30,8 mm puede
incluir una humedad media, así que sumarla podría contarla dos veces. Queda dentro del rango de 3–18 m³/s.

## La tormenta vista por satélite

Imágenes del visor público de EUMETSAT: rayos (LI, cada 5 min) y temperatura de nubes (FCI, cada 10 min). Los valores se
leen de la escala de color y saturan en 20 destellos/5 min y en −80 °C. Programa `scripts/alice54_tormenta.py`; serie en
`docs/datos/alice54/tormenta.json`. Las imágenes no se incluyen aquí.

**12 de octubre, hora local (UTC+2). Distancias a Portinatx:**

| Hora | Observado |
|---|---|
| 06:00–07:20 | Núcleo eléctrico al oeste, a 30–50 km, sobre el mar |
| 07:35–09:45 | 10 o más destellos/5 min a menos de 15 km **sin interrupción**; saturado en buena parte del periodo |
| 07:30–08:00 | La nube pasa de −60 °C a −80 °C o menos en media hora |
| 08:00–09:00 | Centro del núcleo a 8–15 km al oeste y suroeste. Es la hora de los 57,4 mm en la estación |
| 09:00–10:40 | El núcleo deriva al sur de la isla, a 15–30 km, con un repunte de 10:15 a 10:40 |
| 11:00 | Sin rayos a menos de 15 km |

La nube por debajo de −50 °C crece de unos 17.000 a 26.000 km² a menos de 120 km, mientras el núcleo apenas se aleja.

**11 de octubre:** otra tormenta dejó núcleos cerca de 16:20 a 18:40 locales, primero al sur y luego al norte. Coincide con los
43,6 mm que midió la estación de 17:00 a 19:00.

**Interpretación (SUPUESTO):** un núcleo activo casi tres horas y casi anclado a Ibiza, bajo una nube que se expande, es
**compatible con regeneración** sobre el mismo sitio. No lo demuestra: hacen falta el viento en altura, el radar o los
destellos individuales para separar células nuevas de una sola que se mueve despacio.

- Explica por qué IMERG acierta la hora y falla la cantidad: el núcleo mide decenas de km y cambia en minutos.
- La lluvia estimada H60B da unos 37 mm el día 12 y 15 mm la tarde del 11 en Portinatx, también por debajo de la estación.
- Las nubes aparecen desplazadas 10–15 km por el ángulo de visión (paralaje). No se ha corregido.

**Datos nativos.** El catálogo de EUMETSAT tiene los destellos (LFL, unos 0,1 MB cada 10 min) y las imágenes FCI (1 GB cada
10 min) de esas horas. Descargarlos exige cuenta.

### SMAP

Recortes de NASA Harmony en la rejilla original de 9 km (`scripts/alice54_smap.py`, `docs/datos/alice54/smap.json`).

- **SMAP L3, el que mide, no tiene ningún valor de humedad en Ibiza.** Observó la isla en 20 pases de 10 días, pero el mar
  ocupa al menos el 53 % de cada celda y la medida no se hace. Tampoco observó la isla los días 9, 11 y 12 de octubre.
- **SMAP L4 es un modelo que asimila observaciones de satélite**, con su propia lluvia. No se ha comprobado si asimiló
  alguna en la isla, así que no cuenta como confirmación independiente. En la celda de Portinatx, de 0 a 100 cm:

| | Humedad | Agua respecto al 28-09 |
|---|---|---|
| 28-09, fin del día | 0,179 | — |
| 30-09, tras Gabrielle (66 mm de lluvia) | 0,230 | +51 mm |
| 08-10, víspera de Alice | 0,217 | **+38 mm** |

Coincide con el valor alto supuesto antes. ERA5-Land da 16–17 mm con la mitad de lluvia. Ambos modelos conservan algo más
de la mitad de la lluvia de Gabrielle, así que el rango de 16–38 mm deja de ser solo un escalado.

**SMAP L4 se pierde la tormenta principal:** 0,7 mm entre las 06 y las 12 UTC del día 12. No sirve para simularla.

## Lluvia por fases para el experimento factorial (ALICE-60)

Milímetros en la cuenca, o en la celda de Portinatx para SMAP L4. Fases en UTC, según el preregistro de ALICE-60:

| Producto | G: 29-09 a 01-10 | A: 09-10 a 12-10 06 h | M: 12-10, 06 a 11 h |
|---|---|---|---|
| IMERG Early | 48,4 | 43,6 | 27,3 |
| IMERG Late | 55,2 | 56,2 | 21,3 |
| SMAP L4 | 66,4 | 74,5 | 0,7 |

La fase M solo se conoce por la estación de Sant Joan (70 mm). Ningún producto cumple la condición de «forzamiento validado
de forma independiente» del preregistro.

## Límites

- Nada de esto tiene verificación independiente.
- Solo hay una estación, con datos no originales, y no está en la cuenca.
- No hay lluvia validada para la cuenca: los hidrogramas de ALICE-37 siguen dependiendo de la estación de Sant Joan.
