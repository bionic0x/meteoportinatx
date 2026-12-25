# Cota de nieve en todo el mapa: qué perfiles hacen falta

> Estudio del 24-12-2026. **No cambia la cota que se publica;** desde el 25-12-2026 la propuesta se calcula [en paralelo](#cálculo-en-paralelo). Resultados en [`datos/cota-malla/estudio.json`](datos/cota-malla/estudio.json); se reproducen con `scripts/cota_malla_sonda.py` y `scripts/cota_malla_estudio.py`. Proyecto experimental: no es un aviso ni sustituye a los servicios oficiales.

## Respuesta corta

No hace falta una malla. Basta con **mover tres de las cuatro columnas** (norte, Aran y Pallars) a nodos bajos de ARPEGE y pedirlas con su superficie real, sin prolongarlas y con el mismo número de peticiones. En las horas con precipitación se podría afirmar lluvia o nieve el 55 % de las veces, frente al 39 % de hoy. En los puntos de esos tres perfiles, donde hoy no se sabe casi nada, se pasaría del 4 al 36 %.

Por encima de 1.500 m no hay señal de que se acierte menos. En los valles del sur nada cambia: el error seguiría siendo mayor y tendería a cálido. En la vertiente norte francesa no se ha podido comprobar.

## Qué pasa hoy

El motor pide la columna en cuatro puntos sin `elevation=nan` y toma la altitud que devuelve Open-Meteo por la superficie del modelo. Por debajo de ella la cota queda «censurada» y no se afirma nada:

| Perfil | Altitud que usa el motor | Superficie del nodo de ARPEGE más cercano |
|---|---:|---:|
| Norte | 2.282 m | 1.979 m |
| Sur | 1.088 m | 1.320 m |
| Aran | 2.117 m | 1.571 m |
| Pallars | 2.633 m | 2.246 m |

**Comprobado en directo el 25-12-2026:** en las mismas coordenadas, la petición del motor devuelve esas cuatro altitudes, y con `elevation=nan` ARPEGE devuelve 1.979, 1.320, 1.571 y 2.325 m. En el norte, el sur y Pallars, la diferencia de temperatura a 2 m entre las dos respuestas es la que daría subir o bajar la misma columna 6,5 °C por kilómetro. En Aran sale 5,3: ahí es probable que el motor reciba otro nodo, y no se sabe cuál. En Pallars, `elevation=nan` devuelve el nodo vecino del que supuso el estudio (2.325 m en vez de 2.246).

Es lo que ocurre en Les Angles, Ax, Cerler o Boí. En el sur pasa lo contrario: la columna se prolonga 232 m por debajo del modelo sin decirlo.

## Qué se ha comparado

- **Columnas:** 126 nodos de ARPEGE cada 0,1°, del 26-11 al 23-12-2026 (672 horas), de la API histórica de pronósticos de Open-Meteo, con `profile_diag` del motor.
- **Observaciones:** 15.425 horas de bulbo húmedo (Tw), calculado con la temperatura y la humedad de 23 estaciones de Meteocat, 13 de ellas por encima de 1.500 m.
- **«Se puede afirmar»:** se sabe a qué lado de la cota está el punto **y** el motor no duda de que haya hielo en la nube, la misma regla que usa la pantalla «Hoy». «Cota conocida» no mira el hielo.
- «Hoy» es una reconstrucción aproximada (6,5 °C/km, misma humedad relativa).

Horas con precipitación en los 46 puntos:

| Opción | Se puede afirmar | Cota conocida | Error de Tw en estaciones altas | Horas de estaciones altas con dato | Unidades por ciclo |
|---|---:|---:|---:|---:|---:|
| Motor de hoy | 39 % | 54 % | 0,62 °C | 69 % | 11,6 |
| Las cuatro de hoy, con la superficie real | 34 % | 50 % | 0,55 °C | 92 % | 11,6 |
| Control: las cuatro de hoy, llevadas a 1.200 m | 48 % | 90 % | 0,60 °C | 100 % | 11,6 |
| **Tres recolocadas, sur igual** | 55 % | 89 % | 0,55 °C | 100 % | 11,6 |
| Tres recolocadas y prolongadas 150 m, sur igual | 56 % | 92 % | 0,55 °C | 100 % | 11,6 |
| Seis columnas bajas | 48 % | 84 % | 0,54 °C | 100 % | 17,4 |
| Seis columnas bajas, prolongadas 150 m | 53 % | 92 % | 0,54 °C | 100 % | 17,4 |

- **La cota conocida engaña:** el control muestra que se llega al 90 % solo con suponer un gradiente fijo hacia abajo, sin columnas mejores. Recolocar permite afirmar más sin suponer nada en esas tres columnas, cuando el control las baja hasta 1.046 m.
- **Prolongar no compensa:** con precipitación, 150 m añaden medio punto y borran capas cálidas. Solo Camurac perdería mucho sin ella: se quedaría en el 5 %, en vez del 27.
- **El acierto es parecido, no mejor.** En las mismas 796 horas, 0,58 °C frente a 0,62; la diferencia es compatible con cero (IC del 95 %: de −0,19 a +0,02 °C). La columna sur es la misma en las dos.
- **La cobertura sí aumenta:** entre 10 y 23 puntos más de horas en que se puede afirmar (IC del 95 % remuestreando episodios).
- **El resultado depende del nodo, pero no de haberlo elegido bien:** con las 414 combinaciones de nodos bajos de la zona saldría entre el 52 y el 64 %, con una mediana del 58 %. La propuesta queda por debajo de la mediana. Más cobertura no es motivo para cambiar de nodo: sin estaciones no se sabe cuál acierta más.
- **Más columnas no ayudan:** ni 8, ni 12, ni las 49 bajas reducen el error. El nodo propio de cada punto deja la cobertura en el 12 %, porque el terreno de ARPEGE es alto casi en todas partes.
- **Lo que más limita ahora es el hielo de la nube**, no la cota: con cinco niveles de presión el motor a menudo no sabe si habrá copos.
- Las unidades son puntos × variables / 10, con el viento por niveles. La malla de superficie que ya se pide cuesta unas 396.

## Condiciones para llevarlo al motor

1. **`elevation=nan` en las tres columnas recolocadas**, y guardar la superficie real junto al dato. Sin prolongarlas.
2. **La lluvia engelante, siempre con la superficie real.** Prolongar una columna templa el fondo y borra capas cálidas. En las tres recolocadas, 150 m dejarían en 175 las 373 horas-columna con capa cálida, y en 0 las 2 que tienen precipitación.
3. **El sur es una excepción que ya existe hoy.** Se deja como está para no perder los valles de la Cerdanya, pero va prolongada 232 m. Con la superficie real de ese nodo habría 63 horas con capa cálida; como se pide hoy quedan 7. Ninguna de las 63 tenía precipitación en estos datos. La engelante del sur también debería calcularse con la superficie real.
4. **En la divisoria se afirmará menos:** en Envalira se pasa del 81 al 70 % y en Puymorens del 90 al 84 %, porque ahora cuentan de verdad los dos perfiles.
5. **Primero en paralelo**, sin sustituir la cota actual, hasta compararla con días de nieve.

Para pintar la nieve en el mapa, cada zona usaría la columna de su vertiente. Eso está por diseñar y no se ha evaluado aquí.

## Cálculo en paralelo

El motor publica las columnas propuestas en `core.json`, en el bloque `cota_paralela`, junto a la cota de siempre:

- **No la usa nada:** ni los diagnósticos, ni los avisos, ni ninguna pantalla. Si la petición falla, el bloque dice `UNKNOWN` y el resto sale igual.
- **Coste:** una petición más por ciclo, de unas 8 unidades, después de las fuentes principales y sin reintentos. Añade unos 26 kB a `core.json` (menos de 3 kB comprimidos).
- **Columnas:** norte, Aran y Pallars en los nodos propuestos, más el sur con su superficie real, solo para ver la capa cálida que hoy se pierde.
- **Series compactas:** `desde` da la primera hora (UTC) y cada lista lleva un valor por hora. Una columna sin superficie real o con horas salteadas queda en `UNKNOWN`.
- **Historial:** las instantáneas que `archive-gdrive.yml` guarda de lo publicado ya incluyen `core.json`, así que se archiva sin hacer nada más.

`python3 scripts/cota_paralela_compara.py <carpeta con core.json archivados>` cuenta en qué horas con precipitación se puede afirmar con cada cota, qué cambia y cuánta capa cálida se pierde en el sur. **No dice cuál acierta:** decidir el cambio exige además observaciones durante días de nieve.

## Lo que este estudio no demuestra

- **No hay cotas de nieve observadas.** Se comprueba el bulbo húmedo; que el copo llegue unos 300 m por debajo de Tw = 0 °C es una convención del motor, sin calibrar.
- **La vertiente norte francesa no se ha contrastado**, y ahí está buena parte de la mejora.
- **Son 7 episodios, y uno aporta el 68 % de los datos con precipitación.** Los intervalos son orientativos.
- En Pallars, el estudio reconstruyó el motor con un nodo vecino del que probablemente usa, y en Aran el nodo real no se conoce. La revisión probó 60 combinaciones de nodos vecinos y la cobertura de hoy se movió entre el 49 y el 56 % (cota conocida).
- **Valles:** si se prolonga la columna hasta cuatro estaciones situadas entre 106 y 242 m por debajo, el error con precipitación es de 1,20 °C, con +0,95 °C de sesgo. En Das llega a +2,02 °C. Es lo que ocurre hoy en la columna sur, y allí se tiende a decir lluvia de más.
- «Con precipitación» es la que da el modelo (0,1 mm o más), no la medida.
- La API histórica encadena las primeras horas de cada ciclo: no mide el error a 48 o 72 horas.
- Las tres columnas se eligieron a mano entre las seis, que salen de un criterio geométrico.

## Fuentes

- Open-Meteo.com (CC BY 4.0), con datos de Météo-France.
- Meteocat XEMA, datos abiertos de la Generalitat de Catalunya, consultados el 24-12-2026, con lecturas hasta el 23-12-2026. La licencia de los derivados sigue [sin aclarar](GEO-OBS-LICENCIAS-0.8.0.md): solo se guardan estadísticas agregadas. Repetir la descarga es decisión del titular.
