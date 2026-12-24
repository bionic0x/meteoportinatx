# Cota de nieve en todo el mapa: qué perfiles hacen falta

> Estudio del 24-12-2026. **No cambia el motor.** Resultados en [`datos/cota-malla/estudio.json`](datos/cota-malla/estudio.json); se reproducen con `scripts/cota_malla_sonda.py` y `scripts/cota_malla_estudio.py`. Proyecto experimental: no es un aviso ni sustituye a los servicios oficiales.

## Respuesta corta

No hace falta una malla: importa **dónde arranca** cada columna, no cuántas hay. Con **seis columnas de ARPEGE bien colocadas** se podría decir si cae lluvia o nieve en el 90 % de las horas con precipitación, frente al 54 % actual, sin perder acierto.

## Qué pasa hoy (OBSERVADO)

El motor pide la columna en cuatro puntos sin `elevation=nan`. Open-Meteo lleva entonces la temperatura a 2 m hasta el **terreno de ese punto**, y el motor toma esa altitud por la superficie del modelo:

| Perfil | Altitud que usa el motor | Superficie real de ARPEGE en ese nodo |
|---|---:|---:|
| Norte | 2.282 m | 1.979 m |
| Sur | 1.088 m | 1.320 m |
| Aran | 2.117 m | 1.571 m |
| Pallars | 2.633 m | 2.246 m |

Tres de los cuatro caen en zona alta. Por debajo de esa altitud la cota queda «censurada» y no se puede afirmar nada: es lo que ocurre en Les Angles, Ax, Cerler o Boí. En la columna sur pasa lo contrario: se prolonga 232 m por debajo del modelo sin decirlo.

## Qué se ha comparado

- **Columnas:** 126 nodos de ARPEGE cada 0,1°, del 26-11 al 23-12-2026 (672 horas), de la API histórica de pronósticos de Open-Meteo. Se usa `profile_diag` tal cual.
- **Observaciones:** 15.425 horas de bulbo húmedo (Tw), calculado con la temperatura y la humedad de 24 estaciones de Meteocat, 13 de ellas por encima de 1.500 m.
- **Elección de las columnas:** por geometría, entre los 49 nodos con superficie de 1.400 m o menos, sin mirar los aciertos.
- «Hoy» es una **reconstrucción aproximada** (6,5 °C/km, misma humedad relativa), porque la API histórica se pidió con la superficie real.

| Opción | Se puede decir, con precipitación | Se puede decir, todas las horas | Error medio de Tw en estaciones altas, con precipitación | Horas de estaciones altas con dato | Unidades por ciclo |
|---|---:|---:|---:|---:|---:|
| Motor de hoy | 54 % | 62 % | 0,62 °C | 69 % | 11,6 |
| 6 columnas bajas | 80 % | 72 % | 0,55 °C | 100 % | 11,4 |
| 6 columnas bajas, prolongadas 250 m | 90 % | 96 % | 0,55 °C | 100 % | 11,4 |

- **Más columnas no mejoran:** con 8, 12 o las 49, el error frente a las estaciones no baja. Cuatro bien colocadas ya dan casi lo mismo (0,55 °C y 81 %); se proponen seis porque ningún punto del mapa queda a más de 36 km de una, en vez de 44.
- **El nodo propio de cada punto es peor** en cobertura (30 % con precipitación), porque el terreno de ARPEGE es alto casi en todas partes.
- En las mismas horas en que hoy hay dato, seis columnas dan 0,58 °C y el motor 0,62 °C: el acierto es parecido. Lo que se gana es cobertura.
- Las unidades son puntos × variables / 10 y las de las seis columnas no cuentan el viento por niveles, que el motor también usa: con él serían 17,4. La malla de superficie que ya se pide cuesta unas 396.

## Condiciones para llevarlo al motor

1. **La lluvia engelante se calcula con la columna sin prolongar.** Prolongarla templa el fondo y borra la capa cálida: de 601 horas quedan 107, y desaparecen las 10 que tenían precipitación.
2. **La prolongación se declara y se limita a 250 m.** En los valles que caen en ese margen el error con precipitación es de 1,20 °C, con un sesgo cálido de 0,95 °C: allí se tiende a decir lluvia de más. Más abajo, «no se sabe».
3. **`elevation=nan` siempre**, y guardar la superficie real junto al dato.
4. **La vertiente manda antes que la distancia.** Aquí se asigna la columna más cercana; en el motor no debe cruzar la divisoria.
5. **Primero en paralelo.** Publicar la cota nueva junto a la actual, sin sustituirla, hasta compararla con días de nieve.

## Lo que este estudio no demuestra

- **No hay cotas de nieve observadas.** Se comprueba el bulbo húmedo; que el copo llegue unos 300 m por debajo de Tw = 0 °C sigue siendo la convención del motor, sin calibrar.
- **La vertiente norte francesa no se ha contrastado:** no hay estaciones de Meteocat allí. Es donde más cambia el resultado.
- Son 28 días y pocos episodios. Las 1.269 horas con precipitación en estaciones altas no son independientes entre sí, y «con precipitación» es la que da el modelo.
- La API histórica encadena las primeras horas de cada ciclo: no mide el error a 48 o 72 horas.
- «Se puede decir» no significa «acierta».

## Fuentes

Open-Meteo.com (CC BY 4.0), con datos de Météo-France. Meteocat XEMA, datos abiertos de la Generalitat de Catalunya; la licencia de los derivados sigue [sin aclarar](GEO-OBS-LICENCIAS-0.8.0.md), y por eso solo se guardan estadísticas agregadas.
