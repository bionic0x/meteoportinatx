# SnowPappus en relieve real frente al reparto propio

Experimental. No alimenta ningún pronóstico ni aviso. Compara modelos entre sí: **ninguno es la verdad**, y no hay medidas de nieve.

## Qué se puede comparar

H11 **no calcula cuánta nieve mueve el viento**: su operador `drift_step` reparte un flujo que recibe de fuera. Lo único propio que decide cuánta y dónde es la regla ilustrativa `regional_grid_mobile_snow`, sin calibrar. Por eso hay dos preguntas separadas.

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
