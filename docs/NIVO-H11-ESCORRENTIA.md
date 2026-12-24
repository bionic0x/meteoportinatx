# H11 · Por qué no drenaba y cómo se valida

## Diagnóstico, con las 30 ventanas ya vistas

El modelo simulaba 3,0 mm de escorrentía en 24 h y el lisímetro medía 23,1.

**El lisímetro acumula mm en cada media hora.** En 73 intervalos de primavera entre dos mediciones manuales con más de 50 mm esperados, su suma cierra el balance de agua (precipitación más pérdida de SWE) al 95 %. Por intervalo varía bastante (mitad central, 0,69 a 1,25): sostiene las unidades y la acumulación, no la exactitud de cada día. Hasta ahora no se había verificado.

| Cambio aislado | Escorrentía media (mm) |
|---|---:|
| Ninguno | 3,0 |
| Agua inicial del 5 al 10 % | 5,7 |
| Conductividad diez veces mayor | 7,7 |
| Conductividad cien veces mayor | 14,8 |
| Dos días de simulación previa, conductividad antigua | 12,8 |
| Dos días previos y conductividad publicada | 24,4 |

Se reproduce con los modos `causes` (cuatro primeras filas) y `seen` del script.

Pesan dos causas: la **conductividad hidráulica**, fijada en 10⁻⁴ m/s, unas cien veces menor que la de nieve vieja de grano grueso; y el **arranque**, que empezaba sin agua móvil.

## Qué se cambia

`scripts/nivo_h11_drainage.py` calcula la conductividad de cada capa con la permeabilidad de Calonne y otros (2012), su densidad seca y un radio de esfera equivalente supuesto de 0,5 mm. La ley de gravedad, el exponente y la retención del 5 % no cambian. El solver compartido tampoco.

Cada ventana arranca dos días antes. La nieve se supone húmeda si el lisímetro sumó al menos 1 mm en los 7 días previos; si no, fría y seca.

| Ventanas vistas | Media (mm en 24 h) | Error en 24 h (mm) | Error por tramos de 3 h (mm) |
|---|---:|---:|---:|
| Medido | 23,1 | — | — |
| Conductividad antigua | 12,8 | 14,8 | 2,72 |
| **Conductividad publicada** | 24,4 | 7,2 | **1,31** |
| Drenaje instantáneo, mismo modelo | 25,5 | 6,9 | 1,97 |
| Repetir las 24 h anteriores | 20,8 | 8,2 | 1,42 |
| Grado-día más lluvia (factor ajustado aquí) | — | 6,3 | — |

- **En el total diario la ley de drenaje no se nota:** basta con que el agua salga deprisa, y un índice de grado-día acierta al menos igual.
- **En el reparto por horas sí:** frente al drenaje instantáneo, −0,66 mm por tramo (intervalo del 95 %, −0,97 a −0,34).
- **El radio pesa poco en 24 h (7,0 a 7,3 mm), pero sí por horas:** 1,78, 1,31 y 1,12 mm con 0,25, 0,5 y 0,75 mm. Con 0,25 mm no se distingue del drenaje instantáneo. Se mantiene 0,5 mm, fijado antes de ver esto. Suponer nieve fría empeora el error a 10,2 mm.

## Validación, fijada antes de ejecutarla

- **74 ventanas nuevas** de 15 temporadas, en mayo y junio (`docs/datos/geo-obs/nivo-runoff-windows-20261224.json`), a más de 3 días de todo lo usado antes. La regla exige calor y datos completos y **no mira si hubo escorrentía**. La fecha de algunas sí entró, sumada con las demás, en el balance del lisímetro, y la revisión miró totales por meses que las incluyen; eso llevó a elegir mayo y junio.
- **Prueba principal:** menor error que la conductividad antigua en 24 h **y** que el drenaje instantáneo en tramos de 3 h, con los dos intervalos del 95 % por temporadas bajo cero.
- **Habilidad, sin aprobado ni suspenso:** frente a repetir el día anterior y al grado-día. Con las ventanas vistas, la probabilidad de distinguir el modelo del día anterior es solo del 24 al 45 %.
- Por debajo del 90 % de ventanas completas, el resultado es `UNKNOWN`.
- El manifiesto guarda las huellas del código: si cambia, el proceso se niega a ejecutar.

**Cambios antes de ejecutar.** Un primer diseño de 29 ventanas, de marzo a junio, exigía ganar a repetir el día anterior. Se descartó sin ejecutarlo: una revisión independiente estimó un 14 % de probabilidad de concluir algo, y en marzo casi nunca hay escorrentía. La regla de nieve húmeda o fría se añadió al ver las fechas de esa primera lista, no sus datos.

## Límites

- Una sola estación y forzamiento observado, no previsto.
- Solo flujo por la matriz de nieve: sin canales preferentes, capilaridad ni pérdidas laterales.
- El radio y el estado inicial son supuestos. La fórmula se obtuvo con nieve seca y aquí se aplica a nieve húmeda.
- No alimenta previsiones, avisos ni la web. La 0.8.0 sigue en NO GO.
