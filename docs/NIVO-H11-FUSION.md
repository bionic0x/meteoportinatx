# H11 · Las 30 ventanas de fusión de WFJ

Protocolo **fijado antes de la primera ejecución**. Las 30 ventanas de 24 h (15 temporadas entre 2001 y 2016; 15 secas y 15 con precipitación cálida) se eligieron el 22-12-2026 con una regla fija, sin mirar la temperatura superficial ni ningún modelo. La lista está en `docs/datos/geo-obs/nivo-melt-windows-20261222.json` y el proceso comprueba que sus recuentos salen del original.

## Qué se añade al solver de enero

- **Geometría de fusión:** el hielo fundido se lleva su parte de espesor. Antes la capa conservaba el espesor hasta agotar el hielo y la trayectoria se detenía.
- Una capa superficial húmeda de menos de 0,5 cm se une a la siguiente aunque esté seca, conservando masa y energía.

Las variantes de enero no usan estos cambios.

## Protocolo

| Elemento | Elección |
|---|---|
| Variantes | `LEGACY` (dos capas, solver anterior), `MELT` (principal) y `MELT_YEN` |
| Estado inicial | `RIPE` (principal): 0 °C y 5 % de agua. `COLD`: −5 °C y seco, el supuesto anterior |
| Densidad inicial | Último SWE y espesor medidos en los 21 días previos; si no hay, 450 kg/m³ |
| Radiación reflejada | La observada |
| Fase | Lluvia por encima de 1,2 °C |
| Medidas | Error de temperatura superficial y cambio de espesor en 24 h |
| Comparación | Solo ventanas que completan las tres variantes; intervalo del 95 % por temporadas |

Referencias mínimas: persistencia de la temperatura inicial y espesor sin cambios.

## Límites

- Forzamiento observado, no previsto; y es la misma estación de los trabajos anteriores.
- La temperatura y la humedad iniciales de la nieve son supuestos, no medidas.
- No se conoce con certeza cómo acumula el lisímetro: la escorrentía se describe, no se puntúa.
- Tras esta ejecución las ventanas dejan de ser inéditas. Ajustar parámetros con ellas exigiría otras nuevas.
