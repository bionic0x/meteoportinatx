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

**La nieve húmeda no significa lo mismo en los dos.** H11 empieza con un 5 % de agua en masa, justo su umbral de drenaje; Crocus retiene algo más. Por eso Crocus se ejecuta dos veces: con el agua de H11 (`SAME`) y con su propio umbral (`FULL`). Una tercera ejecución, solo informativa, usa el albedo propio de Crocus.

## Protocolo, fijado antes de ejecutar las 74 ventanas

- **Medidas:** error absoluto del total de 24 h y error medio de los ocho tramos de 3 h.
- **Diferencia H11 menos Crocus** por ventana, con intervalo del 95 % remuestreando temporadas.
- **Gana un modelo** solo si los cuatro intervalos (dos arranques de Crocus, dos errores) quedan del mismo lado de cero. Si no, `NOT_DISTINGUISHED`, y se informa de cada uno.
- Menos del 90 % de ventanas comunes: `UNKNOWN`. Un descuadre de agua de más de 0,1 mm detiene el proceso.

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
