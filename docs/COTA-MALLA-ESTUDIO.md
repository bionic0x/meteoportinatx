# Cota de nieve en todo el mapa: qué perfiles hacen falta

> Estudio del 24-12-2026. **No cambia el motor.** Resultados en [`datos/cota-malla/estudio.json`](datos/cota-malla/estudio.json); se reproducen con `scripts/cota_malla_sonda.py` y `scripts/cota_malla_estudio.py`. Proyecto experimental: no es un aviso ni sustituye a los servicios oficiales.

## Respuesta corta

No hace falta una malla. Basta con **mover tres de las cuatro columnas** (norte, Aran y Pallars) a nodos bajos de ARPEGE, con el mismo número de peticiones. En las horas con precipitación se podría afirmar lluvia o nieve el 56 % de las veces, frente al 39 % de hoy. En los puntos de esos tres perfiles, donde hoy no se sabe casi nada, se pasaría del 4 al 38 %.

Por encima de 1.500 m no hay señal de que se acierte menos. En los valles el error es mayor y tiende a cálido. En la vertiente norte francesa no se ha podido comprobar.

## Qué pasa hoy

El motor pide la columna en cuatro puntos sin `elevation=nan` y toma la altitud que devuelve Open-Meteo por la superficie del modelo. Por debajo de ella la cota queda «censurada» y no se afirma nada:

| Perfil | Altitud que usa el motor | Superficie del nodo de ARPEGE más cercano |
|---|---:|---:|
| Norte | 2.282 m | 1.979 m |
| Sur | 1.088 m | 1.320 m |
| Aran | 2.117 m | 1.571 m |
| Pallars | 2.633 m | 2.246 m |

**DEDUCIDO, no comprobado en directo:** la primera columna es la altitud del terreno de ese punto y no la del modelo. En tres de los cuatro coincide con el relieve publicado a menos de 10 m, y la malla de superficie del motor, pedida igual, también sigue al terreno. La comparación directa no se pudo hacer porque la API agotó su cuota. Tampoco se sabe qué nodo elige Open-Meteo en cada punto, así que la segunda columna es aproximada.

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
| **Tres recolocadas y prolongadas 150 m, sur igual** | 56 % | 92 % | 0,55 °C | 100 % | 11,6 |
| Seis columnas bajas | 48 % | 84 % | 0,54 °C | 100 % | 17,4 |
| Seis columnas bajas, prolongadas 150 m | 53 % | 92 % | 0,54 °C | 100 % | 17,4 |

- **La cota conocida engaña:** el control muestra que se llega al 90 % solo con suponer un gradiente fijo hacia abajo, sin columnas mejores. Lo que aporta recolocar es suponer mucho menos (150 m, en vez de hasta 1.046) y afirmar más.
- **El acierto es parecido, no mejor.** En las mismas 796 horas, 0,58 °C frente a 0,62; la diferencia es compatible con cero (IC del 95 %: de −0,19 a +0,02 °C). La columna sur es la misma en las dos.
- **La cobertura sí aumenta:** entre 10 y 23 puntos más de horas en que se puede afirmar (IC del 95 % remuestreando episodios).
- **Más columnas no ayudan:** ni 8, ni 12, ni las 49 bajas reducen el error. El nodo propio de cada punto deja la cobertura en el 12 %, porque el terreno de ARPEGE es alto casi en todas partes.
- **Lo que más limita ahora es el hielo de la nube**, no la cota: con cinco niveles de presión el motor a menudo no sabe si habrá copos.
- Las unidades son puntos × variables / 10, con el viento por niveles. La malla de superficie que ya se pide cuesta unas 396.

## Condiciones para llevarlo al motor

1. **La lluvia engelante se calcula con la columna sin prolongar.** Prolongarla templa el fondo y borra capas cálidas: en las seis columnas, con 150 m, de 601 horas-columna quedan 254, y de 10 con precipitación quedan 2.
2. **La prolongación se declara y se limita a 150 m.** Con precipitación, 250 m no aportan casi nada más.
3. **`elevation=nan` en las columnas recolocadas**, y guardar la superficie real junto al dato.
4. **En la divisoria se afirmará menos:** en Envalira se pasa del 81 al 69 % y en Puymorens del 90 al 79 %, porque ahora cuentan de verdad los dos perfiles.
5. **Primero en paralelo**, sin sustituir la cota actual, hasta compararla con días de nieve.

Para pintar la nieve en el mapa, cada zona usaría la columna de su vertiente. Eso está por diseñar y no se ha evaluado aquí.

## Lo que este estudio no demuestra

- **No hay cotas de nieve observadas.** Se comprueba el bulbo húmedo; que el copo llegue unos 300 m por debajo de Tw = 0 °C es una convención del motor, sin calibrar.
- **La vertiente norte francesa no se ha contrastado**, y ahí está buena parte de la mejora.
- **Son 7 episodios, y uno aporta el 68 % de los datos con precipitación.** Los intervalos son orientativos.
- **Valles:** prolongando la columna hasta cuatro estaciones situadas entre 106 y 242 m por debajo, el error con precipitación es de 1,20 °C, con +0,95 °C de sesgo. En Das llega a +2,02 °C. Allí se tiende a decir lluvia de más.
- «Con precipitación» es la que da el modelo (0,1 mm o más), no la medida.
- La API histórica encadena las primeras horas de cada ciclo: no mide el error a 48 o 72 horas.
- Las tres columnas se eligieron a mano entre las seis, que salen de un criterio geométrico.

## Fuentes

- Open-Meteo.com (CC BY 4.0), con datos de Météo-France.
- Meteocat XEMA, datos abiertos de la Generalitat de Catalunya, consultados el 24-12-2026, con lecturas hasta el 23-12-2026. La licencia de los derivados sigue [sin aclarar](GEO-OBS-LICENCIAS-0.8.0.md): solo se guardan estadísticas agregadas. Repetir la descarga es decisión del titular.
