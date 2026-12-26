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

## Resultado (26-12-2026)

Congelado en `53c2520` y ejecutado una sola vez. Un intento anterior lo rechazó el control de huellas por un error de formato, antes de simular ninguna ventana. Las 74 ventanas se completaron y el agua cuadra a 0,005 mm. Datos por ventana en [`nivo-crocus-h11-20261226.json`](datos/geo-obs/nivo-crocus-h11-20261226.json).

| 74 ventanas (medido: 15,2 mm en 24 h) | Media (mm) | Error 24 h (mm) | Error por tramos de 3 h (mm) |
|---|--:|--:|--:|
| **H11** | 16,9 | 4,6 | **0,98** |
| Crocus, agua de H11 | 15,5 | 5,0 | 1,61 |
| Crocus, su umbral | 16,5 | 5,4 | 1,71 |
| Crocus, su umbral y su albedo | 15,1 | 6,6 | 1,67 |

| H11 menos Crocus; negativo favorece a H11 | Diferencia (mm) | Intervalo del 95 % |
|---|--:|--:|
| 24 h, agua de H11 | −0,44 | −1,39 a 0,55 |
| 24 h, umbral de Crocus | −0,88 | −1,85 a 0,18 |
| 3 h, agua de H11 | −0,63 | −0,93 a −0,31 |
| 3 h, umbral de Crocus | −0,72 | −1,02 a −0,40 |

- **Total del día: no se distinguen** (`NOT_DISTINGUISHED`). No demuestra que sean iguales; la prueba tenía poca potencia para esto.
- **Reparto por horas: H11 acierta más de media** (`H11_BETTER`), con los dos arranques. Gana en 47 de las 74 ventanas frente a Crocus con el mismo agua, no en todas, y él mismo retiene de más entre las 15 y las 24 h UTC.

Escorrentía media de cada tramo de 3 h (mm), desde las 00 h UTC:

| Tramo | 0–3 | 3–6 | 6–9 | 9–12 | 12–15 | 15–18 | 18–21 | 21–24 |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| Medido | 0,97 | 0,67 | 0,69 | 1,80 | 3,47 | 3,51 | 2,40 | 1,71 |
| H11 | 1,16 | 0,93 | 0,75 | 1,46 | 2,96 | 4,03 | 3,34 | 2,30 |
| Crocus, agua de H11 | 0,37 | 0,14 | 1,35 | 5,01 | 4,93 | 2,30 | 0,76 | 0,66 |

**Crocus vacía el agua demasiado pronto:** concentra la salida entre las 9 y las 15 h UTC, y por la tarde y la noche casi no le queda. No es un desfase de datos: la radiación se centra a las 11,1 h UTC tanto en Crocus como en lo observado, pero la salida se centra a las 12,8 h en Crocus y a las 14,4 h en el lisímetro. **La causa está en el código:** en esta configuración, cada capa pasa todo el exceso de agua a la siguiente en el mismo paso (`SNOWCROREFRZ`), sin tiempo de tránsito; H11 sí lo calcula. La revisión independiente lo comprobó con un pulso artificial de 10 mm de lluvia: en Crocus empieza a salir en los primeros 5 minutos, con 1 m o con 3 m de nieve; en H11, con 1 m, tarda más de 4 horas. Encaja con que H11 con drenaje instantáneo cometa un error parecido en estas ventanas (1,76 mm).

## Qué no dice

- **H11 no es «mejor que Crocus» en general.** Gana en una medida, en una estación, con deshielo de primavera, y con ventajas de partida. No se compararon la temperatura, la densidad ni la estructura del manto.
- Por horas, H11 tampoco se distingue de [repetir el día anterior](NIVO-H11-ESCORRENTIA.md) (1,05 mm).
- H11 usa un estado inicial y una retención pensados para él; Crocus se usó con sus opciones por defecto, sin ajustar. SURFEX tiene otras que no se probaron.
- En alguna ventana, la radiación absorbida por Crocus se aparta de la observada hasta un 3,5 %.
- 70 de las 74 ventanas empiezan con nieve húmeda: la seca queda casi sin probar.
- Estas ventanas dejan de ser inéditas para Crocus.
