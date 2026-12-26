# SnowPappus en relieve real frente al reparto propio

Experimental. No alimenta ningún pronóstico ni aviso. Compara modelos entre sí: **ninguno es la verdad**, y no hay medidas de nieve.

## Qué se puede comparar

El proyecto tiene dos piezas de reparto por viento, y **ninguna es de H11**, que es el modelo de calor y agua por capas y aquí no se ejecuta. `drift_step` (NIVO-09) solo reparte un flujo que recibe de fuera. Lo único propio que decide cuánta y dónde es la regla ilustrativa `regional_grid_mobile_snow`, sin calibrar. Por eso hay dos preguntas separadas.

## Protocolo, fijado antes de ejecutar

- **Relieve:** Masella, Port d'Envalira y Ordino-Arcalís; 20 × 20 celdas de 250 m, cota media de Copernicus GLO-30.
- **Tiempo artificial:** −10 °C, sin sol, 29 h de nevada (145 mm) con viento de 1 m/s y después 12 h con viento general de 12 m/s a 10 m, del norte, noroeste y oeste. Nueve casos, cada uno con y sin transporte.
- **Viento de cada celda para SnowPappus:** el general por el factor de abrigo del proyecto (`factor_viento`, de 0,5 a 1,5). Es una hipótesis, no viento medido. En el borde es cero para que la nieve no salga de la malla.
- **Regla propia:** el mismo viento general, el mismo abrigo y los mismos 145 mm, todos móviles.
- **Comparación:** las 196 celdas interiores, sin las tres del borde.

| Pregunta | Criterio |
|---|---|
| ¿Se conserva la nieve en relieve real? | En los nueve casos, descuadre de 0,5 mm o menos en cada celda y del 0,1 % o menos en total |
| Con el mismo flujo, ¿`drift_step` da lo mismo que SnowPappus? | Diferencia de 1 mm o menos en todas las celdas |
| ¿Quitan y ponen nieve en los mismos sitios? | COMPATIBLE: correlación de rangos ≥ 0,5 y mismo signo ≥ 75 % en al menos 7 de 9 casos. INCOMPATIBLE: mediana < 0,3 o < 60 %. Si no, PARCIAL |

El signo se compara donde ambos cambian 1 mm o más. **Ambos parten del mismo índice de abrigo**, así que un acuerdo probaría poco; un desacuerdo dice más. El caso se ensayó antes solo con un relieve sintético.

## Resultado del 26-12-2026

Datos por celda en [`nivo-snowpappus-relieve-20261226.json`](datos/geo-obs/nivo-snowpappus-relieve-20261226.json); relieve en [`nivo-relieve-glo30-20261226.json`](datos/geo-obs/nivo-relieve-glo30-20261226.json).

| Pregunta | Veredicto | Lo observado |
|---|---|---|
| Conservación | **PASA** | Descuadre máximo de 0,001 mm por celda y de 0,0003 % en total |
| Mismo flujo | **PASA** | `drift_step` y SnowPappus difieren 0,12 mm como máximo, sublimación incluida |
| Mismos sitios | **PARCIAL** | Cumple 1 de 9 casos; medianas de 0,44 y 75 % |

| Zona | Viento | Correlación | Mismo signo | Celdas donde ambos cambian | Erosión SnowPappus | Erosión propia |
|---|---|--:|--:|--:|--:|--:|
| Masella | N | 0,47 | 85 % | 125 | 3664 | 2483 |
| Masella | NO | 0,34 | 75 % | 132 | 3506 | 3662 |
| Masella | O | 0,37 | 78 % | 131 | 1865 | 3858 |
| Port d'Envalira | N | 0,44 | 86 % | 83 | 1808 | 1762 |
| Port d'Envalira | NO | 0,41 | 69 % | 96 | 2186 | 2612 |
| Port d'Envalira | O | 0,37 | 74 % | 88 | 1931 | 2055 |
| Ordino-Arcalís | N | 0,45 | 73 % | 103 | 1954 | 3022 |
| Ordino-Arcalís | NO | 0,49 | 72 % | 123 | 2254 | 4416 |
| Ordino-Arcalís | O | 0,52 | 79 % | 106 | 1840 | 3933 |

La erosión es la suma en las 196 celdas, en mm.

## Qué significa

- «Mismo flujo: PASA» **prueba poco**: `drift_step` recibe los mismos flujos y direcciones que ya cierran el balance. Solo confirma que suma bien; los 0,12 mm son sublimación.
- La regla ilustrativa no sustituye a SnowPappus. Coinciden a medias aunque comparten el índice de abrigo, y la cantidad erosionada va de 0,7 a 2,1 veces la de SnowPappus.
- **El porcentaje de mismo signo es optimista.** Solo cuenta el 56 % de las celdas. Observado después, sin criterio previo: SnowPappus cambia la nieve en el 99 % de las celdas y la regla propia en el 57 %, porque solo la mueve hacia una vecina más abrigada.

## Límites

- Nada de esto dice cuál acierta: faltan medidas de nieve sobre el terreno.
- El viento por celda es una hipótesis geométrica; un viento calculado sobre el relieve podría cambiar el patrón.
- Un solo episodio artificial, seco y frío. No se ha probado fusión, viento variable ni nieve vieja.
- **La comparación no es simétrica.** SnowPappus recibe un viento distinto en cada celda; la regla propia, el viento general y el contraste de abrigo entre vecinas. Con viento del noroeste, la regla mueve en diagonal y SnowPappus reparte entre el sur y el este.
- El factor de viento llega a sus topes (0,5 o 1,5) en hasta 97 de las 196 celdas de un caso, y ahí SnowPappus no distingue unas de otras.
- Por azar, el acuerdo de signo rondaría el 50 %.
- La malla de 250 m no ve cornisas ni canales.
- Hubo tres ejecuciones. La primera se detuvo por espacio en disco y desde entonces se escriben solo las tres variables usadas, tras comprobar en un caso sintético que salen idénticas. La segunda la cortó un límite de tiempo con 15 de 18 casos completos. El programa solo muestra resultados al final, así que ninguna los mostró, y no se consultaron; esto último lo declara quien la ejecutó y no puede comprobarse. Criterios y umbrales no cambiaron.
