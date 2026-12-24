# H11 · Las 30 ventanas de fusión de WFJ

Protocolo **fijado antes de la primera ejecución** (confirmación `04f611b`). Las 30 ventanas de 24 h (15 temporadas entre 2001 y 2016; 15 secas y 15 con precipitación cálida) se eligieron el 22-12-2026 con una regla fija, sin mirar la temperatura superficial ni ningún modelo. La lista está en `docs/datos/geo-obs/nivo-melt-windows-20261222.json` y el proceso comprueba que sus recuentos salen del original.

## Qué se añade al solver de enero

- **Geometría de fusión:** el hielo fundido se lleva su parte de espesor. Antes la capa conservaba el espesor hasta agotar el hielo y la trayectoria se detenía.
- Una capa superficial húmeda de menos de 0,5 cm se une a la siguiente aunque esté seca, conservando masa y energía.

Las variantes de enero no usan estos cambios y su resultado en WFJ es el mismo. El bucle común sí cambió en dos casos límite: capas iniciales de pocos milímetros y restos de redondeo al cerrar la media hora.

## Protocolo

| Elemento | Elección |
|---|---|
| Variantes | `LEGACY` (dos capas, solver anterior), `MELT` (principal) y `MELT_YEN` |
| Estado inicial | `RIPE` (principal): 0 °C y 5 % de agua. `COLD`: −5 °C y seco, el supuesto anterior |
| Densidad inicial | Último SWE y espesor medidos en los 21 días previos; si no hay, 450 kg/m³ |
| Radiación reflejada | La observada; albedo 0,8 por debajo de 50 W/m² o si el dato no es utilizable |
| Fase | Lluvia por encima de 1,2 °C |
| Medidas | Error de temperatura superficial y cambio de espesor en 24 h |
| Comparación | Solo ventanas que completan las tres variantes; intervalo del 95 % por temporadas |

Referencias mínimas: persistencia de la temperatura inicial y espesor sin cambios.

## Primera ejecución (24-12-2026), la única con ventanas inéditas

Confirmación `04f611b`. Densidad inicial observada en las 30 ventanas. Estado `RIPE`:

| | `LEGACY` | `MELT` | `MELT_YEN` | Referencia mínima |
|---|---:|---:|---:|---:|
| Ventanas completadas, de 30 | 12 | 14 | 14 | — |
| Error de temperatura superficial, RMSE (°C) | 1,73 | 1,43 | 1,50 | 3,34 |
| Error del cambio de espesor en 24 h, RMSE (cm) | 6,2 | 1,9 | 1,9 | 5,0 |
| Escorrentía media simulada (mm) | 0,05 | 0,002 | 0,002 | lisímetro: 14,9 |

Los intervalos no están ajustados por comparaciones múltiples y no se fijó antes un criterio de éxito. Los errores usan las 12 ventanas que completan las tres variantes. `MELT` frente a `LEGACY`, media por ventana e intervalo del 95 %: −0,37 °C (−0,62 a −0,10) y −4,0 cm (−5,6 a −2,3).

- **Menos de la mitad termina.** Las 16 paradas de `MELT` tienen la misma causa: con rocío sobre nieve a 0 °C, el solver no encontraba equilibrio entre depositar agua o hielo. Los errores de la tabla describen solo las ventanas que terminan, no las 30.
- **El contraste de espesor con `LEGACY` no demuestra habilidad:** ese solver no reduce espesor al fundir. La referencia válida es «sin cambios».
- **La mejora no se puede atribuir a una sola pieza:** `MELT` cambia a la vez malla, compactación, geometría de fusión y cierre de la superficie.
- **El agua no llega a la base en 24 h y el lisímetro sí la registra.** La causa no está aislada. `RIPE` empieza justo en la retención mínima, sin agua móvil, y en pruebas sintéticas la nieve fina sí drena y la de más de 1 m no. Pueden pesar el estado inicial, el tiempo de tránsito o la ley de drenaje.

## Corrección posterior

El hueco se cierra calculando la fracción de hielo que equilibra la superficie a 0 °C (`mixed_zero`). No añade parámetros y está desactivado para los demás usos del solver. Como se decidió **después** de ver qué ventanas se detenían, lo que se obtenga con ella es desarrollo, no prueba inédita.

## Segunda ejecución (24-12-2026), con la corrección

Confirmación `a68a75c`, ejecución [51588331207](https://github.com/bionic0x/meteoportinatx/actions/runs/51588331207). `MELT` y `MELT_YEN` completan **30 de 30** con los dos estados iniciales; `LEGACY`, que no usa la corrección, sigue en 12 y 16. Las 12 ventanas comunes de `RIPE` dan los mismos errores que antes.

`MELT` en las 30 ventanas, frente a referencias que no necesitan modelo. Las diferencias son medias por ventana con intervalo del 95 % por temporadas; negativo es mejor:

| | `RIPE` (principal) | `COLD` |
|---|---:|---:|
| Error de temperatura superficial, RMSE (°C) | 1,26 | 1,63 |
| Frente a persistencia (°C) | −0,75 (−1,41 a −0,18) | −0,31 (−1,14 a 0,38) |
| Frente a 0 °C constante (°C) | −0,68 (−1,19 a −0,28) | −0,23 (−0,95 a 0,32) |
| Error del cambio de espesor en 24 h, RMSE (cm) | 1,7 | 1,8 |
| Frente a «sin cambios» (cm) | −4,2 (−5,0 a −3,2) | −4,1 (−4,9 a −3,3) |

- **El espesor mejora con los dos estados iniciales.** La temperatura superficial solo mejora con claridad si se supone nieve a 0 °C y húmeda: depende de un supuesto no medido.
- `MELT_YEN` no aporta nada sobre `MELT` en estas ventanas.
- **Escorrentía sin resolver:** 3,0 mm simulados de media frente a 23,1 del lisímetro. Con nieve fina se acerca (40,5 frente a 43,5 mm en junio de 2008; 34,2 frente a 37,0 en junio de 2014); con espesores mayores queda casi siempre en cero.
- El albedo fijo solo se usó en 2 de las 773 etiquetas diurnas.

## Límites

- Forzamiento observado, no previsto; y es la misma estación de los trabajos anteriores.
- La temperatura y la humedad iniciales de la nieve son supuestos, no medidas.
- La escorrentía se describe, no se puntúa: entonces no se había verificado cómo acumula el lisímetro. Después sí (`docs/NIVO-H11-ESCORRENTIA.md`).
- Tras la primera ejecución las ventanas dejan de ser inéditas. Ajustar parámetros con ellas exigiría otras nuevas.
