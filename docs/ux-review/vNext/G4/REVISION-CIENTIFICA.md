# Revisión científica del mapa vNext con datos reales (G4, #146)

> **Quién la hace.** Un agente automático de revisión, independiente de quien escribió el código. **No es una persona experta** en meteorología ni en cartografía, y su revisión no sustituye a la de una. Criterios: control de calidad geoespacial (`gis-qa-engineer`), geografía física, análisis meteorológico y contraste de afirmaciones con pruebas.
>
> **Qué se ha revisado.** El commit `7fde49d6` del PR 896, con los datos publicados el 25-12-2026 a las 08:21 UTC y con casos fabricados. No es un aviso oficial.

## Veredicto

**Defendible con condiciones.** La regla de fase es prudente y coincide con la de «Hoy». El mapa calla cuando el motor no sabe. Antes de tomarlo como base de una pantalla pública hay que corregir tres cosas:

1. **Los perfiles cruzan la divisoria.** Parte de la vertiente norte recibe la cota de la vertiente sur.
2. **La temperatura en un sitio cualquiera no es la de su altitud,** aunque la pantalla enseñe esa altitud al lado.
3. **«Hasta 12 km» no es la distancia al perfil.** La columna del modelo puede quedar a más de 50 km.

Cada afirmación lleva una marca: **OBSERVADO** (medido o leído en el código), **SUPUESTO** o **UNKNOWN** (no se sabe).

## Límite principal

El 25-12-2026 no había precipitación en la malla. **La fase sobre el mapa no se ha contrastado con ninguna nevada.** Las cifras de abajo usan las cotas reales de ese día con una lluvia forzada de 5 mm en 3 horas. Miden cómo se comporta la regla, no si acierta.

## 1. Lluvia, mezcla o nieve

### Lo que está bien (OBSERVADO)

- **Tres horas a la vez.** Hay nieve solo si el terreno supera la cota de cuajado más alta de las tres horas, y lluvia solo si queda por debajo de la cota de copo más baja. Entre medias, mezcla. Es una elección prudente.
- **Lo que no se sabe se dice.** Quedan sin fase el terreno bajo una cota censurada, las horas con hielo dudoso y las que no tienen cota.
- **Mapa y «Hoy» no se contradicen.** Se compararon 546 pares de punto y hora en cada uno de seis casos (cotas reales, nieve, mezcla, censura, divisoria y hielo dudoso): 0 contradicciones. Con las cotas reales, el mapa calla en 33 donde «Hoy» sí dice algo.

### Dónde engaña

**S1. Los perfiles cruzan la divisoria (P1, OBSERVADO; la línea de cresta es aproximada).** Cada zona toma el perfil del punto con nombre más cercano en línea recta, sin mirar la vertiente. Al norte de Andorra, el más cercano es Arcalís o Soldeu, que usan el perfil **sur**.

- El 18 % de las celdas a más de 4 km al norte de la cresta usa un perfil meridional.
- De los sitios de esa vertiente donde el mapa afirma una fase, el **62 %** lo hace con un perfil del sur o del Pallars.
- En el 89 % de esos, el perfil norte habría dicho otra cosa, casi siempre «no se sabe» (SUPUESTO en cuanto a «casi siempre»: no se separó por tipos).

El mapa parece saber más precisamente donde el motor sabe menos. Con flujo del norte, las dos vertientes pueden tener masas de aire y nubosidad muy distintas.

**S2. «Hasta 12 km» se refiere al punto con nombre, no a la columna del modelo (P1, OBSERVADO).** La distancia real a la columna de ARPEGE tiene una mediana de 21 km, y el 80 % de la zona cubierta está a más de 12 km. El máximo es de 53 km en el perfil sur, 40 en el Pallars, 34 en el norte y 19 en Aran.

**S3. El límite entre fases es más fino que lo que se conoce (P2, OBSERVADO).** La cota sale de una columna con cinco niveles de presión y de una convención sin calibrar (el copo llega 300 m por debajo del cero de bulbo húmedo). Si la altitud o la cota cambiaran 100 m, cambiaría la fase en el 23 % de los sitios donde el mapa afirma algo; con 300 m, en el 46 %. El dibujo sobre un relieve detallado sugiere una precisión que no existe.

**S4. Entre dos perfiles, la cota se interpola (P2, OBSERVADO en un caso fabricado).** En una franja de unos 2,5 km se mezclan las dos cotas. Con una de 1.000 m y otra de 2.200, en el 10 % de esa franja el mapa pinta una fase que ninguno de los dos perfiles da. Con las cotas reales de ese día no ocurrió.

**S5. Valles cerrados y aire frío (UNKNOWN).** Un único perfil no ve las inversiones de valle. El mapa puede dibujar lluvia en un fondo de valle bajo cero. «Hoy» avisa de la lluvia engelante; el mapa no.

## 2. Precipitación

- **Intervalo correcto (OBSERVADO).** Cada bloque va de una hora antes de la etiqueta a dos después, como suma el motor, y la pantalla lo dice.
- **Muestreo, no media (P2).** La malla toma un valor de AROME cada 5 km y rellena entre nodos. AROME HD trabaja a 1,5 km: una celda pequeña puede caer entre dos nodos y no verse, o una muestra extrema extenderse a su alrededor. La interpolación suaviza el dibujo, no añade detalle.
- **Umbral no declarado (P2, OBSERVADO en el código).** Por debajo de 0,3 mm en 3 horas el mapa queda limpio y la leyenda no lo dice. «Hoy» sí distingue «inapreciable» de cero.
- **Transición entre bloques.** Va rotulada «Interpolado», y es correcto. No representa el avance de la lluvia: mezcla dos acumulados.

## 3. Viento y temperatura

- **Mismo modelo y misma hora (OBSERVADO).** La racha y la dirección de cada flecha salen del mismo punto, modelo y etiqueta horaria.
- **No son la misma magnitud (P2).** El largo es la racha máxima de la hora anterior; el rumbo es el del viento medio a esa hora. SUPUESTO: así lo define el proveedor. Con viento flojo o cambiante, el rumbo puede no ser el de la racha.
- **Una hora de cada tres (P2, OBSERVADO).** La racha corresponde a la hora de la etiqueta, no al máximo del bloque. Un pico entre dos etiquetas no se ve, y puede quedar por debajo de la «racha máxima en 24 h» de «Hoy».
- **S6. Temperatura fuera de los puntos con nombre (P1, OBSERVADO).** Se interpola entre nodos de 5 km sin corregir la altitud del sitio pulsado, que aparece al lado.
  - Cerca de la Tossa d'Alp, el mapa dice **8,8 °C a 2.504 m**. En el punto con nombre, a la misma hora, dice **3,6 °C a 2.530 m**.
  - En 559 comparaciones, la diferencia tiene una mediana de 1,4 °C y supera 4,4 °C en el 5 %. El máximo es de 7,1 °C.
  - El README lo atribuye a «la altitud del modelo». No es exacto: la altitud de cada nodo publicado se aparta 26 m de mediana del relieve, así que es la del terreno del nodo.

## 4. Estaciones

- **Regla razonable:** menos de 3 km y 200 m de desnivel, con distancia y desnivel a la vista en el panel. Son supuestos sin validar.
- **S7. En el mapa el valor lleva el nombre del punto, no el de la estación (P2, OBSERVADO).** «Soldeu 11,2°» es de una estación a 1,5 km y 108 m más abajo. Hay que abrir el panel para saberlo.
- **Representatividad:** ese día, con media hora de diferencia, La Molina marcaba 9,1 °C y Das −1,7 °C. Es compatible con una inversión, habitual en la Cerdanya, y muestra que 200 m de desnivel pueden ser demasiado en un fondo de valle.
- **Antigüedad:** pasadas 6 horas las estaciones siguen a la vista, marcadas como antiguas. Es correcto.

## 5. Avisos oficiales

- **Bien acotado (OBSERVADO):** se refieren al punto elegido y a «ahora», sin contorno, con organismo, zona y vigencia. No se dibuja ninguna zona inventada.
- **S8. Contradicción menor (P2, OBSERVADO).** Si se ha consultado y no hay avisos, la tarjeta lo explica, pero la lista de capas dice «Sin dato». No es lo mismo.

## 6. Escenarios esquemáticos y vista Atmósfera

**Física (coherente con el protocolo GEO-07):**

- **Bloqueo.** Aire del norte, estable y con poco viento, que se frena y sigue a lo largo de la sierra. En el hemisferio norte, el aire frenado frente a una barrera tiende a desviarse a su izquierda; viniendo del norte, eso es **hacia el este**, como en el dibujo. «Frío» no es la condición: lo es la **estabilidad**. Conviene decir «aire estable, a menudo frío».
- **Paso por encima.** Viento fuerte o aire poco estable: correcto.
- **Lo que falta.** El protocolo tiene un régimen intermedio, y sus umbrales no están calibrados. La frase «la realidad mezcla los dos casos» lo cubre.

**Riesgo de leerlos como previsión:** el rótulo «Escenario esquemático, no es previsión» está en la tarjeta, la leyenda y el panel.

- **S9 (P2, OBSERVADO).** Con datos reales, la cabecera sigue diciendo «Vista previa con datos reales… Datos calculados hace 5 min» encima del dibujo. Es el único texto que lo contradice, y debe cambiar en esa vista.

**Atmósfera:** con datos reales solo muestra rachas a 10 m, así que el nombre promete más de lo que hay. En el ejemplo, las isobaras son de superficie y se dibujan a 3.400 m por claridad. El README lo declara; la pantalla debería decirlo también.

## 7. Coherencia entre vistas

- **Mapa, línea de tiempo, panel y «Hoy»:** sin contradicciones de fase en los seis casos. Las figuras en 2D y 3D son coherentes a la vista; no se compararon píxel a píxel.
- **S10. Antigüedad (P1, OBSERVADO en un caso fabricado).** Si el motor publica perfiles guardados de hace 5,5 horas, una hora después el mapa dice «hace 60 min» y pinta la nieve. En la misma página, «Hoy» dice «hace 7 h. Son antiguos». El mapa solo cuenta la edad de la malla. La publicación actual no reutiliza esos perfiles, así que hoy no ocurre en la web.
- **S11. Cálculo caducado (P2, OBSERVADO).** El mapa se vacía, pero la línea de tiempo conserva las marcas de lluvia y nieve sin advertencia propia.

## Condiciones

**Antes de aceptar la puerta G4:**

1. No asignar a una zona un perfil de la otra vertiente. Si no se puede decidir, «no se sabe».
2. Corregir la temperatura por altitud, o decir a qué altitud corresponde, o no darla fuera de los puntos con nombre.
3. Contar en el mapa la edad de los perfiles y los puntos, no solo la de la malla.
4. Decir la distancia real a la columna del modelo, no «12 km».

**Antes de cualquier uso público:**

5. Contrastar la fase con varios episodios de nieve observados, también en la vertiente norte.
6. Mostrar el límite de fase como una franja, no como una línea.
7. Declarar el umbral de 0,3 mm y que la racha es de una hora de cada tres.
8. Revisión por una persona con formación en meteorología de montaña.

## Lo que no se ha comprobado

- Acierto de la fase, la precipitación o el viento frente a observaciones.
- Episodios reales de precipitación en el mapa.
- Diferencia entre la lluvia de la malla y la del punto con nombre: ese día las dos eran cero.
- La línea de cresta usada es la simplificada del propio prototipo, no una divisoria calculada.
- El nodo exacto de ARPEGE que recibe el motor en cada perfil.

---

# Qué se ha hecho con cada hallazgo

> Escrito por el autor del cambio, no por el revisor. El informe de arriba queda como se entregó, sobre el commit `7fde49d6`.

| Hallazgo | Respuesta |
|---|---|
| S1, perfiles que cruzan la divisoria | **Corregido.** El relieve se reparte en cuencas y cada sitio solo toma el perfil de un pueblo o estación de su misma cuenca, a menos de 12 km. Cimas y collados no cuentan. Si no hay ninguno, no se sabe |
| S2, distancia a la columna | **Se dice en pantalla** en los puntos con nombre («la columna del modelo está a 16 km») y en el README. Con el reparto por cuencas queda en 19 km de mediana y 44 de máximo |
| S3, límite más fino que lo que se conoce | **Pendiente.** Con el reparto nuevo, 100 m cambiarían el 18 % de lo afirmado (mismas cotas). Dibujar una franja es la condición 6, para antes de un uso público |
| S4, cota interpolada entre perfiles | **Corregido.** Donde cambia el perfil queda una franja sin dato |
| S5, valles con aire frío | **Pendiente**: el motor no publica lo necesario en cada sitio |
| S6, temperatura de otra altitud | **Corregido.** Fuera de los puntos con nombre solo se da si la malla y el sitio difieren menos de 200 m (supuesto); si no, se dice por qué falta |
| S7, valor de estación con nombre de punto | **Corregido en parte.** La leyenda dice que es de una estación próxima, y el nombre va en el panel y en el texto accesible |
| S8, «Sin dato» cuando no hay avisos | **Corregido:** «ninguno en la consulta» |
| S9, cabecera de datos reales en Escenarios | **Corregido** |
| S10, edad de los perfiles | **Corregido.** Cuenta la parte más vieja: malla, puntos o perfiles |
| S11, línea de tiempo caducada | **Corregido:** sus marcas pasan a «no se sabe» |
| Umbral de 0,3 mm y racha de una hora | **En la leyenda** |
| «Aire frío y estable» | **Corregido:** «aire estable, a menudo frío» |

Siguen abiertas las condiciones 5, 6 y 8 para cualquier uso público: contrastar con nevadas observadas, dibujar el límite como una franja y que lo revise una persona con formación en meteorología de montaña.
