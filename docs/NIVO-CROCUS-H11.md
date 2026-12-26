# Crocus frente a H11 con agua de deshielo medida

Experimental. Compara dos modelos con medidas de una estación, Weissfluhjoch (Suiza, 2540 m). No alimenta ningún pronóstico ni aviso.

## Qué se compara

El agua que sale de la base de la nieve, que un lisímetro mide cada media hora. H11 ya se evaluó en [74 ventanas de mayo y junio](NIVO-H11-ESCORRENTIA.md); aquí Crocus simula las mismas, sin ajustarle nada.

| Dato | Los dos modelos |
|---|---|
| Tiempo observado | Los mismos datos cada media hora; lluvia por encima de 1,2 °C |
| Nieve inicial | Mismo espesor y densidad medidos; húmeda o seca con la misma regla; dos días previos de simulación |
| Radiación absorbida | La observada. A Crocus, que calcula su propio albedo, se le corrige la entrante hasta que absorbe lo mismo |
| Grano | Esfera equivalente de 0,5 mm de radio, el supuesto de H11 |
| Suelo | H11, sin flujo de calor; Crocus, suelo a 0 °C |
| Viento y calor del aire | **Distinto:** H11 usa un coeficiente fijo (0,002); Crocus, su propia ley con los sensores a 5 m del suelo menos el espesor |

**La nieve húmeda no significa lo mismo en los dos.** H11 empieza con un 5 % de agua en masa, justo su umbral de drenaje; Crocus retiene el 5 % de los poros, que es más por debajo de unos 490 kg/m³ y menos por encima. Por eso Crocus se ejecuta dos veces: con el agua de H11 (`SAME`) y con su propio umbral (`FULL`). Una tercera ejecución, solo informativa, usa el albedo propio de Crocus.

## Protocolo, fijado antes de ejecutar las 74 ventanas

- **Medidas:** error absoluto del total de 24 h y error medio de los ocho tramos de 3 h.
- **Diferencia H11 menos Crocus** por ventana, con intervalo del 95 % remuestreando temporadas.
- **Un veredicto para el día y otro para las horas.** Gana un modelo si los intervalos con los dos arranques de Crocus quedan del mismo lado de cero. Si no, `NOT_DISTINGUISHED`.
- Un fallo de Crocus deja esa ventana incompleta. Con menos del 90 % completas, `UNKNOWN`. Un descuadre de agua de más de 0,1 mm cuenta como fallo.
- **Potencia, estimada con el ensayo:** es muy probable distinguirlos por horas y muy poco (en torno al 5 %) en el total diario. Un empate en 24 h no demostrará que sean iguales.
- El protocolo, el código y los resultados de H11 quedan congelados con sus huellas en [`nivo-crocus-h11-congelado-20261226.json`](datos/geo-obs/nivo-crocus-h11-congelado-20261226.json); si algo cambia, el proceso se niega a ejecutar.

Una revisión independiente, anterior a la ejecución, cambió dos cosas: había un solo veredicto que exigía ganar en todo, casi imposible de alcanzar, y un fallo detenía la prueba entera. También midió la sensibilidad de Crocus en 8 ventanas de ensayo: sensores a 8 m, −1,0 mm; suelo a 2 °C, +0,9 mm; grano y edad, 0,03 mm o menos.

**Ventaja de partida de H11:** sus resultados en estas ventanas ya se conocían, y sus reglas de estado inicial se diseñaron para él. Para Crocus son inéditas.

## Ensayo con las 30 ventanas ya vistas

Sirvió para montar Crocus y descubrió dos problemas:

- **SURFEX lee el agua inicial de la nieve (`XLWCSNOW`) y no la usa.** Crocus arrancaba seco y su error en 24 h subía de 7,3 a 8,9 mm. Se corrige en el archivo de estado inicial, sin tocar el modelo.
- **La salida es instantánea.** Con un valor cada media hora se perdían pulsos de agua; se usa cada paso de 5 minutos y el balance cierra a 0,001 mm.

| Ventanas de ensayo (medido: 23,1 mm) | Media (mm) | Error 24 h (mm) | Error por tramos de 3 h (mm) |
|---|--:|--:|--:|
| H11 | 24,4 | 7,2 | 1,31 |
| Crocus, agua de H11 | 21,0 | 7,4 | 1,95 |
| Crocus, su umbral | 21,5 | 7,3 | 1,97 |
| Crocus, su umbral y su albedo | 18,9 | 8,9 | 1,93 |
