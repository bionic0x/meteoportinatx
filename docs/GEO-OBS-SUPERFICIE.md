# Piloto de superficie: temperatura (LST) y albedo

**Experimental.** No es un aviso, no está validado físicamente y no alimenta ningún producto. El primer intento (24-12-2026) descargó 12 archivos y ninguna fecha alcanzó la cobertura exigida. El segundo (25-12-2026), con días despejados, tampoco, aunque se quedó cerca en temperatura. Los 24 originales están archivados en el Drive privado.

## Segunda selección (25-12-2026)

**Por qué falló la primera.** Fijaba el 1 de febrero de cada año sin mirar el cielo. Los cuatro días estaban nublados en el Pirineo: a mediodía llegaba entre el 8 y el 45 % de la radiación de un día despejado. El decodificador de temperatura sí funciona: el 1-2-2016 aceptó el 100 % de los píxeles de temperatura en Weissfluhjoch.

| Primer intento | 2014 | 2015 | 2016 | 2017 |
|---|---:|---:|---:|---:|
| Transparencia a mediodía, Weissfluhjoch | 0,51 | 0,53 | 0,76 | 0,30 |
| Transparencia a mediodía, Pirineo | 0,08 | 0,26 | 0,30 | 0,45 |
| Estaciones cubiertas, temperatura | 0 | 0 | 0 | 2 |
| Estaciones cubiertas, albedo | 0 | 0 | 0 | 0 |

**Cómo se eligen ahora.** `scripts/nasa_surface_dates.py` ordena los días por **radiación solar medida en tierra** en Weissfluhjoch y en Malniu, Cadí Nord y Ulldeter (XEMA). No consulta nada del satélite: ni valores, ni calidad, ni nubes. El orden y la regla exacta están en [`nasa-surface-dates-20261225.json`](datos/geo-obs/nasa-surface-dates-20261225.json).

| Orden | Temperatura (VNP21) | Transparencia mínima | Ángulo de visión estimado, Pirineo y Weissfluhjoch | Albedo (MCD43) | Días despejados de 16, en el peor macizo |
|---:|---|---:|---:|---|---:|
| 1 | 8-3-2014 | 0,93 | 9° y 50° | 8-3-2012 | 10 |
| 2 | 22-3-2013 | 0,93 | 20° y 33° | 14-3-2014 | 10 |
| 3 | 6-3-2015 | 0,92 | 2° y 45° | 8-4-2015 | 8 |
| 4 | 10-3-2016 | 0,92 | unos 48° en el Pirineo | 20-2-2017 | 8 |

- Se toma el mejor día de cada año y se ordenan los años por puntuación. Se saltan las fechas sin un archivo único en el catálogo: el 7-3-2014, con dos, y el 24-3-2012, con ninguno.
- Cada producto tiene ahora sus propias fechas: la temperatura necesita un mediodía despejado; el albedo, dos semanas.
- Los dominios, los umbrales de cobertura y el tope de 128 MiB por archivo **no cambian**. El peor caso son 12 archivos y unos 808 MB.
- Que el suelo reciba sol no garantiza que el algoritmo acepte el píxel: la nieve puede confundirse con nube. Si ninguna fecha cumple, el resultado vuelve a ser `UNKNOWN`.
- Con ángulos grandes el píxel crece y las estaciones pequeñas pueden quedar sin ver. El ángulo se informa, no filtra.
- **Riesgo en el albedo.** El filtro exige que el producto marque el píxel como tierra. En el primer intento descartó en Weissfluhjoch píxeles que sí tenían observaciones, y un número distinto cada año. No se sabe aún qué valor traían. El filtro no cambia, pero el recibo cuenta ahora los valores encontrados (`land_water_type`): si vuelve a fallar por esto, se podrá revisar con los originales archivados, sin descargar de nuevo.
- El relleno de ese campo se llama ahora `LAND_TYPE_FILL`. Antes figuraba como `NOT_LAND`, que sugería agua.
- Una revisión independiente detectó antes de fusionar que el primer cálculo usaba para Weissfluhjoch años fuera de 2012–2017. Corregirlo cambió dos fechas de temperatura.

### Resultado del segundo intento

Ejecución [51704718853](https://github.com/bionic0x/meteoportinatx/actions/runs/51704718853): 12 archivos descargados, archivados y releídos en otra máquina con el mismo resultado. **Estado: `UNKNOWN` en los dos productos.**

**Temperatura: cerca, y ya no es la nubosidad real.** Se exigen 6 estaciones cubiertas, una media del 50 % y Weissfluhjoch.

| Fecha | Estaciones cubiertas | Media de las estaciones | Weissfluhjoch |
|---|---:|---:|---:|
| 8-3-2014 | 1 | 9 % | 0 % |
| 22-3-2013 | 0 | 9 % | 50 % |
| 6-3-2015 | 3 | 19 % | 100 % |
| 10-3-2016 | **5** | **46 %** | 100 % |

La mayoría de los píxeles rechazados llevan el código de nube 2 y sí traen temperatura. Coincide siempre con la calidad obligatoria 1, lo que encaja con «cerca de una nube» en los extractos de la guía. Con el sol medido en tierra por encima del 90 % del máximo, lo más probable es que el producto confunda nieve o relieve con nube y descarte también lo que la rodea. Falta confirmarlo.

**Contraste con el suelo.** En las cuatro pasadas en que Weissfluhjoch tiene al menos la mitad de los píxeles aceptados, la mediana del satélite se parece a la temperatura medida de la nieve:

| Pasada (UTC) | Píxeles | Satélite (°C) | Medido (°C) | Diferencia (°C) |
|---|---:|---:|---:|---:|
| 22-3-2013, 12:30 | 4 | −3,2 | −2,6 | −0,6 |
| 6-3-2015, 12:48 | 7 | −5,8 | −7,0 | +1,2 |
| 1-2-2016, 12:18 | 14 | −2,4 | −2,1 | −0,3 |
| 10-3-2016, 12:06 | 11 | −5,3 | −4,7 | −0,6 |

La diferencia media es de −0,1 °C y el error absoluto medio, de 0,7. Son cuatro casos de un solo lugar, y se compara un punto con píxeles de 750 m o más: es una señal favorable, no una validación.

**Albedo: este producto no sirve aquí con la calidad exigida.** Ninguna fecha pasó de una estación cubierta, ni siquiera con 10 u 11 días de observación en Weissfluhjoch.

- La causa principal es `MANDATORY_QA`: el producto recurre a la inversión de magnitud, menos fiable, casi siempre.
- El tipo de superficie **no** es el problema. Los valores son tierra (1), algunos bordes de agua (2) y relleno (255). El relleno coincide exactamente con los píxeles sin estado de nieve: ahí no hubo ninguna inversión. En Ordino Arcalís pasa en todos los píxeles tres de las cuatro fechas.
- Repetir con otras fechas no lo arreglaría. Haría falta otra fuente, por ejemplo Sentinel-2, o aceptar una calidad menor y declararlo.

### Relectura de los originales de temperatura

Autorizada por el titular el 25-12-2026. `scripts/nasa_lst_review.py` lee de Drive las ocho pasadas VNP21 archivadas, sin descargar nada de la NASA. Pregunta: **¿sirven los píxeles con temperatura marcados con el código de nube 2?**

El método se fijó antes de leer la temperatura de ningún píxel dudoso. Sí se conocían los recuentos de calidad y las medianas de los limpios. Está en [`nasa-lst-review-20261225.json`](datos/geo-obs/nasa-lst-review-20261225.json), con dos contrastes:

1. **Weissfluhjoch:** los píxeles a 1,5 km o menos frente a la temperatura de la nieve medida, interpolada a la hora de la pasada.
2. **Estaciones XEMA con sol medido y estable:** diferencia entre la temperatura del satélite y la del aire. Cada píxel dudoso se compara con los limpios de la misma pasada **a 300 m de altitud o menos**. La del aire no es la del suelo; por eso se comparan los dos grupos entre sí y no con la verdad.

La primera versión no emparejaba por altitud. Una revisión independiente mostró que así el relieve se confundiría con la nube: los dudosos están arriba, en la nieve, y los limpios abajo. Siguen sin controlarse la nieve de cada píxel ni la distancia entre estaciones.

| Se consideran utilizables si | Límite |
|---|---|
| Weissfluhjoch: mediana de la diferencia de los dudosos | 2 °C como máximo |
| Weissfluhjoch: error absoluto medio de los dudosos | 1 °C más que los limpios, como máximo |
| Estaciones: desplazamiento de los dudosos respecto a los limpios | 2 °C como máximo |

Hacen falta al menos 10 píxeles dudosos de 3 fechas en Weissfluhjoch, y 3 fechas con 5 parejas de estaciones. Con menos, el resultado es `UNKNOWN`. Los límites son criterios de diseño, no umbrales calibrados.

También se cuenta qué dice la máscara de nubes donde el suelo medía sol claro y donde medía cielo cubierto, y qué fechas pasarían la cobertura si se admitieran los dudosos.

En Weissfluhjoch hay 18 píxeles dudosos en 3 fechas, y la mitad son de un día realmente nublado (1-2-2014): el resultado se publica también por fecha. Las lecturas de Meteocat no se guardan en el repositorio; se piden de nuevo y deben coincidir con su huella.

Las fechas ya se habían usado. Es **análisis de desarrollo**: no cambia el `UNKNOWN` del piloto ni admite datos por sí solo.

#### Resultado (25-12-2026): utilizables con una regla declarada

Ejecución [51753569772](https://github.com/bionic0x/meteoportinatx/actions/runs/51753569772). Se cumplen los tres límites.

| Contraste | Limpios | Dudosos | Límite |
|---|---:|---:|---:|
| Weissfluhjoch, píxeles | 36 | 18 | 10 dudosos |
| Weissfluhjoch, mediana de la diferencia con la nieve medida (°C) | −0,2 | 0,0 | ±2 |
| Weissfluhjoch, error absoluto medio (°C) | 1,2 | 0,7 | 2,2 |
| Estaciones, desplazamiento a igual altitud (°C) | — | +0,7 | ±2 |

El desplazamiento es la mediana de 7 fechas, con 68 parejas. Por fecha va de −2,2 a +2,0 °C: dos de las siete rozan o superan el límite, así que un valor suelto puede fallar más que la media.

**La máscara de nubes falla en la montaña con sol.** Donde el suelo medía sol claro y estable:

| Estaciones con sol medido | Limpio | Dudoso | Nube |
|---|---:|---:|---:|
| Por debajo de 1500 m (477) | 89 % | 8 % | 1 % |
| Desde 1500 m (63) | 29 % | 52 % | 16 % |

**Pero el código dudoso no garantiza cielo despejado.** De 150 casos con cielo cubierto medido, 22 eran dudosos y 5 limpios. Por eso la regla exige comprobar el sol en tierra.

**Regla que se puede declarar:** admitir los píxeles dudosos solo si la radiación medida en tierra indica cielo claro a la hora de la pasada, y publicarlos como provisionales.

Con ella, las **cuatro fechas despejadas** alcanzarían la cobertura que exigía el piloto:

| Fecha | Estaciones cubiertas, antes | Con la regla | Media, con la regla |
|---|---:|---:|---:|
| 22-3-2013 | 0 | 6 | 75 % |
| 8-3-2014 | 1 | 7 | 76 % |
| 6-3-2015 | 3 | 9 | 95 % |
| 10-3-2016 | 5 | 7 | 75 % |

**Límites**

- En Weissfluhjoch solo hay 18 píxeles de tres fechas, y 9 son de un día con poca radiación (la mitad de la de cielo claro). Solo una fecha tiene limpios y dudosos a la vez.
- En las estaciones se compara con el aire, no con el suelo, y no se controla si cada píxel tenía nieve.
- Son fechas ya usadas y pocas pasadas. El resultado del piloto sigue siendo `UNKNOWN`; aplicar la regla sería una decisión nueva, y una prueba limpia pediría fechas no vistas.

### Prueba con fechas nuevas (ejecutada: parcial)

`scripts/nasa_lst_trial.py` comprueba la regla en fechas que no se han visto. La selección, los originales y los criterios están fijados en [`nasa-lst-trial-20261225.json`](datos/geo-obs/nasa-lst-trial-20261225.json). El titular autorizó la descarga el 25-12-2026, en un único intento.

**Regla que se prueba:** un píxel dudoso se admite solo si el suelo mide cielo claro y estable en la pasada.

**Fechas:** 22-2-2012, 14-3-2012, 14-4-2013, 24-4-2013, 23-2-2014, 17-4-2014, 28-3-2015, 9-4-2015, 19-2-2017, 16-3-2017, 7-4-2017, 20-4-2017. Son doce, unos 1000 MB en total. Se eligieron solo con el sol medido en tierra en Weissfluhjoch y en tres estaciones altas del Pirineo, separadas al menos 8 días entre sí y de las ya usadas para temperatura. Tres quedan a pocos días de fechas del piloto de albedo, que es otro producto y no dio valores. Se saltaron el 24-3-2012, sin original que cubra los dos lugares, y el 17-3-2014, con dos.

Se evalúan **las doce**, sin parar en la primera buena ni sustituir ninguna.

| Se confirma si se cumple todo | Límite | Muestra mínima |
|---|---|---|
| Weissfluhjoch: mediana de la diferencia de los dudosos con la nieve medida | ±2 °C | 10 píxeles de 3 fechas |
| Weissfluhjoch: error absoluto medio de los dudosos | el de los limpios más 1 °C | 10 limpios |
| Estaciones: intervalo al 90 % del desplazamiento medio por fecha, a altitud parecida | entero dentro de ±2 °C | 6 fechas con 5 parejas |
| Estaciones desde 1500 m: el mismo intervalo, solo con ellas | entero dentro de ±2 °C | 6 fechas con 3 parejas |

| Veredicto | Cuándo |
|---|---|
| Confirmada | Se cumple todo |
| Parcial | Se cumplen los tres primeros, pero desde 1500 m el intervalo no cabe o falta muestra. **No valdría para montaña** |
| No confirmada | Falla uno de los tres primeros o el intervalo de montaña queda entero fuera |
| `UNKNOWN` | Falta muestra en los tres primeros |

Una revisión independiente avisó de que el primer límite de montaña, una mediana sin intervalo, aprobaría un sesgo real de 2 °C la mitad de las veces. Se cambió antes de descargar nada, porque es donde se usaría la regla.

Si falla el transporte, se puede reanudar con la misma selección y otra autorización del titular. El fallo no muestra ningún resultado.

**Por qué doce fechas.** Son simulaciones con la dispersión de la relectura, no garantías:

- **Todas las estaciones:** aprobaría un sesgo real de 2 °C entre el 3 y el 5 % de las veces, y uno de 0,7 °C, entre el 95 y el 99 %.
- **Desde 1500 m:** aprobaría uno de 2 °C el 5 % de las veces y uno de 0,7 °C, entre el 60 y el 80 %; menos si a alguna fecha le falta muestra. En la relectura, ese desplazamiento cambió de −2,2 a +2,7 °C según la fecha, así que un resultado parcial es muy posible.
- **Weissfluhjoch:** solo hubo píxeles dudosos en 2 de las 5 fechas despejadas. La probabilidad de reunir tres fechas ronda el 82 %, contando lo incierta que es esa proporción.

**Qué no prueba**

- Solo días muy despejados. Un resultado favorable no valdría para días con nubes parciales.
- En las estaciones se compara con el aire, no con el suelo, y no se controla la nieve de cada píxel.
- En algunas fechas el sensor de Weissfluhjoch mide hasta 0,4 °C sobre cero, imposible en nieve: ese es su margen de error. Se deja tal cual.
- La cobertura con la regla se informa, pero no decide. Cuenta estaciones de esquí, así que solo tendría valor si el veredicto es «confirmada».
- Un `UNKNOWN` por falta de muestra en Weissfluhjoch no oculta un mal resultado de montaña: ese intervalo se publica siempre.

#### Resultado (25-12-2026): parcial, sin confirmar en montaña

Ejecución [51769972981](https://github.com/bionic0x/meteoportinatx/actions/runs/51769972981). Las doce fechas se descargaron y evaluaron. Otra máquina repitió el resultado, idéntico, leyendo solo de Drive.

| Contraste | Resultado | Límite | ¿Cumple? |
|---|---:|---:|---|
| Weissfluhjoch: mediana de la diferencia de los dudosos (74 píxeles, 9 fechas) | +0,6 °C | ±2 °C | Sí |
| Weissfluhjoch: error absoluto medio de los dudosos | 1,3 °C | 2,6 °C (1,6 de los limpios más 1) | Sí |
| Estaciones: intervalo del desplazamiento medio (12 fechas) | −1,0 a +0,7 °C | dentro de ±2 °C | Sí |
| Estaciones desde 1500 m: el mismo intervalo (6 fechas) | −4,6 a +9,5 °C | dentro de ±2 °C | **No** |

**Qué queda establecido:** en días muy despejados, los píxeles dudosos son tan buenos como los limpios sobre la nieve de Weissfluhjoch y en el conjunto de estaciones. **Para la montaña del Pirineo no se puede afirmar:** el intervalo es tan ancho que ni la confirma ni la descarta.

Por eso la regla **no se aplica** a las estaciones de esquí. Con ella, 10 de las 12 fechas alcanzarían la cobertura del piloto, y sin ella ninguna; pero esa cuenta solo tendría valor con el veredicto «confirmada».

#### Contraste de montaña sobre nieve medida (exploración)

El contraste de la prueba emparejaba por altitud, pero no por nieve, y mezclaba nieve con suelo descubierto. `scripts/nasa_lst_snow.py` lo repite solo en estaciones desde 1500 m con 300 mm o más de nieve medida, en las veinte pasadas ya evaluadas. No descarga nada de la NASA. Resultado en [`nasa-lst-snow-20261225.json`](datos/geo-obs/nasa-lst-snow-20261225.json).

**Sobre nieve en fusión, los píxeles dudosos del Pirineo superan a menudo los 0 °C que la nieve no puede pasar.**

| Contraste | Resultado | Solidez |
|---|---|---|
| Dudosos sobre nieve en fusión (42 píxeles, 12 fechas) | mediana +2,2 °C; 18 a 2 °C o menos de cero; máximo +14,7 °C | Aguanta: mediana de 2,0 a 2,2 °C al quitar cualquier estación y de 1,5 a 2,5 °C con otros umbrales |
| Dudosos menos limpios, solo sobre nieve (10 fechas) | +2,0 °C de media; intervalo de +0,6 a +3,3 °C | Frágil: solo un indicio |

El primero usa una referencia física: con sol y el aire a 4 °C o más, la superficie de la nieve está cerca de cero. En Weissfluhjoch, con esas condiciones, el 89 % de 304 medidas está a 2 °C o menos de cero.

El segundo es frágil porque seis de las diez fechas tienen un solo píxel limpio y no se empareja la altitud. Con un metro o más de nieve baja a +0,9 °C (de −0,8 a +2,5) y, restando la temperatura del aire, a +1,6 °C (de −0,8 a +4,0).

**Qué se deduce:** en estas estaciones del Pirineo, la temperatura de un píxel dudoso no puede tomarse como temperatura de la nieve cuando hay fusión.

**Qué no se sabe**

- **Si los limpios fallan igual.** Solo hay tres sobre nieve en fusión, así que no se puede culpar a la marca de nube.
- **Cuánta nieve hay en cada píxel.** El espesor se mide en un punto, y el centro del píxel puede estar a 1200 m.

**Límites:** las fechas y los resultados ya se conocían y los umbrales se eligieron viéndolos. Es una exploración: no cambia el veredicto «parcial», pero desaconseja gastar otra descarga en confirmar la regla para montaña tal como está. El catálogo de Meteocat da el espesor en centímetros, pero los valores (hasta 3594) solo son verosímiles en milímetros; así se han leído.

#### El calor se asocia a bosque o a menor altitud (exploración)

`scripts/build_lst_terrain.py` calcula el bosque en una ventana de unos 850 m alrededor de cada estación, con el mapa ESA WorldCover de 2021. No usa datos de la NASA. La tabla está en [`nasa-lst-terrain-20261225.json`](datos/geo-obs/nasa-lst-terrain-20261225.json). Estos son los mismos 42 píxeles dudosos sobre nieve en fusión:

| Entorno de la estación | Píxeles | Mediana | Error absoluto medio | Máximo |
|---|---:|---:|---:|---:|
| Sin bosque (5 % o menos; 7 estaciones, ventanas desde 2252 m) | 22 | +1,4 °C | 1,7 °C | +3,3 °C |
| Con bosque (25 % o más; 4 estaciones, ventanas de 2045 a 2217 m) | 20 | +2,9 °C | 4,5 °C | +14,7 °C |

- **Hay una asociación clara.** Se mantiene al quitar cualquier estación o fecha y dentro de la misma pasada.
- **Con las estaciones no se sabe si es el bosque o la altitud** (lo separa el apartado siguiente). Las cuatro estaciones con bosque son también las cuatro más bajas, y con once estaciones no se pueden separar.
- **La mezcla es físicamente posible.** Con copas o suelo a unos 20 °C, basta con que ocupen cerca del 10 % del píxel para la mediana general. Los valores extremos exigen que ocupen la mayor parte.
- **Sin bosque queda un resto de +1,4 °C sin explicar.** Puede ser roca, error del producto o ambos.

**Límites**

- El factor se buscó después de ver los datos, entre varios. Repartiendo al azar la etiqueta «con bosque» entre las estaciones, solo 1 de cada 330 repartos da tanta diferencia; contando la búsqueda, la probabilidad ronda el 6 %.
- El centro del píxel puede estar a 1200 m de la estación. Con una ventana de ese radio la asociación se debilita.
- Solo vale con 300 mm o más de nieve. Con menos también hay valores muy altos sin bosque: 23,8 °C con 72 mm.
- El mapa de bosque es de 2021 y las pasadas, de 2012 a 2017.

**Qué supone para las estaciones de esquí.** Es la parte de cada dominio con 5 % de bosque o menos en la ventana:

| Dominio | Sin bosque |
|---|---:|
| Grandvalira | 41 % |
| Ordino-Arcalís | 39 % |
| Porté-Puymorens | 37 % |
| Pal-Arinsal | 23 % |
| Masella y La Molina | 18 % |
| Font-Romeu, Les Angles y Formiguères | 0 % |

Fuentes: © ESA WorldCover project 2021, contiene datos Copernicus Sentinel modificados (CC BY 4.0); límites © OpenStreetMap contributors (ODbL).

Si la causa fuera el bosque, el dato podría llegar a servir en la parte alta de algunas estaciones y no en otras. **No está validado:** haría falta una prueba con fechas no vistas.

#### Separar bosque, altitud y marca de nube (ejecutado)

`scripts/nasa_lst_cause.py` lo comprueba píxel a píxel. Lee de Drive ocho originales ya archivados: las pasadas con cielo claro y nieve en fusión. No descarga nada de la NASA ni escribe en Drive. Las pasadas, las huellas y el método están fijados en [`nasa-lst-cause-20261225.json`](datos/geo-obs/nasa-lst-cause-20261225.json) antes de abrir ningún píxel de fuera de las estaciones.

Compara píxeles entre 2000 y 2400 m cambiando un factor e igualando los demás que se conocen. **La nieve de cada píxel no se conoce.**

| Factor | Qué se compara | A igual |
|---|---|---|
| Bosque | 25 % o más frente a 5 % o menos, solo de 2200 a 2400 m | franja de 100 m, orientación y marca |
| Altitud | 2000-2200 m frente a 2200-2400 m, sin bosque | orientación y marca |
| Marca de nube | dudosos frente a limpios | franja, orientación y bosque |

Cada factor es **relevante** si el intervalo al 90 % entre pasadas queda entero por encima de +1 °C, **contrario** si queda entero por debajo de −1 °C, y **pequeño** si cabe entero entre −1 y +1 °C. En cualquier otro caso, o con menos de 6 pasadas, queda sin determinar. Solo cuentan las casillas con 10 píxeles por lado en 6 pasadas o más, y se publican todas.

**Cómo leerlo**

- Un bosque «relevante» apoya la mezcla. Un bosque **«pequeño» no la descarta**: si el terreno sin bosque también ha perdido la nieve, los dos están cálidos. Por eso se compara por encima de 2200 m, donde es más probable que quede nieve.
- Una altitud «relevante» puede ser solo que abajo haya menos nieve.
- La marca de nube puede coincidir con más o menos nieve; tampoco se controla.
- La elección de pasadas tiene bordes: el 9-4-2015 entra con 4,0 °C justos y el 22-3-2013 queda fuera con 3,7.
- Son fechas ya usadas: explica, no valida.

##### Resultado (25-12-2026): el bosque es relevante

Ejecución [51816586920](https://github.com/bionic0x/meteoportinatx/actions/runs/51816586920), con ocho pasadas y todas las casillas en [`nasa-lst-cause-result-20261225.json`](datos/geo-obs/nasa-lst-cause-result-20261225.json).

| Factor | Media | Intervalo al 90 % | Pasadas | Lectura fijada |
|---|---:|---:|---:|---|
| Bosque (con menos sin) | +4,1 °C | +2,6 a +5,6 | 8 | Relevante |
| Altitud (abajo menos arriba, sin bosque) | +4,1 °C | +1,6 a +6,5 | 8 | Relevante |
| Marca (dudosos menos limpios) | −2,9 °C | −4,2 a −1,7 | 7 | Contrario |

- **Bosque.** En los píxeles dudosos, los de bosque son más cálidos en las 28 casillas comparables, entre +1,2 y +13,1 °C, a la misma franja de 100 m y orientación. La única casilla comparable de píxeles limpios va al revés: −5,9 °C el 14-3-2012.
- **Altitud.** Todo el efecto está en las laderas sur, sobre todo en primavera. En las norte, los dudosos cambian solo de +0,3 a +0,8 °C en las ocho pasadas. Encaja con que abajo y al sur falte nieve, no con un efecto propio de la altura.
- **Marca de nube.** Los dudosos no son más cálidos, sino más fríos que los limpios. La única casilla con datos en seis pasadas o más es de bosque, así que la media vale solo para ahí.

**Exploración posterior.** El 8-3-2014, con la nieve más continua, dudosos y limpios sin bosque difieren entre −0,4 y +0,5 °C en siete casillas. En dos fechas hay limpios sin bosque más de 15 °C por encima de los dudosos: seis de siete casillas el 14-3-2012 y una de cuatro el 9-4-2015. Una hipótesis es que la máscara marque más a menudo como dudosa la nieve que el suelo descubierto. No está probada: el 8-3-2014 hubo 302 píxeles limpios sin bosque.

**Qué se deduce:** el calor se asocia al bosque a igual altura, y no hay indicio de que la marca de nube vaya unida a más calor.

**Dos explicaciones siguen abiertas:** que las copas y el suelo se calienten dentro del píxel, o que a la misma altura haya menos nieve donde hay bosque. Para distinguirlas haría falta conocer la nieve de cada píxel.

**Qué no se deduce**

- Que la temperatura sin bosque sea correcta: ahí no se midió la nieve de cada píxel, y el 37 % de los dudosos de 2200 a 2400 m pasa de +2 °C.
- Que la regla valga para montaña: son ocho fechas ya usadas. El veredicto sigue siendo «parcial».

Lo que sigue describe el diseño común y la primera selección.

## Qué se elegirá y por qué no se puede elegir a posteriori

El manifiesto [`nasa-surface-pilot-20261224.json`](datos/geo-obs/nasa-surface-pilot-20261224.json) fija los granules exactos. El código lleva la huella SHA-256 de esa selección: cambiar una fecha, un dominio o un umbral hace fallar la carga.

- **Fechas de la primera selección, en este orden:** 1 de febrero de 2014, 2015, 2016 y 2017.
- **Productos:** VNP21 v002 (L2, 750 m nominales, pasada diurna), MCD43A3 v061 y MCD43A2 v061 (500 m nominales, tesela h18v04).
- **Dominios:** las nueve estaciones (Masella, La Molina, Grandvalira, Ordino Arcalís, Pal Arinsal, Font-Romeu, Les Angles, Formiguères y Porté-Puymorens) son su límite OSM versionado. Weissfluhjoch, que no es una estación de esquí en esos datos, es un disco de 1,5 km alrededor del punto de medida.
- **Píxeles de un dominio:** los píxeles nativos cuyo centro cae dentro. La misma regla vale para todos.
- **Dominio visto y cubierto:** está visto si tiene al menos 4 píxeles nativos, y cubierto si además se admite al menos el 50 %. Los rellenos cuentan en el denominador. Solo un dominio cubierto publica valores; el resto queda `UNKNOWN`.
- **Cobertura exigida a una fecha**, las tres condiciones a la vez:
  1. Weissfluhjoch está cubierto.
  2. La media simple de las estaciones vistas es de al menos el 50 %. Las no vistas no entran en la media y se listan aparte.
  3. Al menos 6 de las 9 estaciones están cubiertas.
- **Decisión:** la primera fecha que cumple, por separado para LST y para albedo. Si ninguna cumple, el resultado es `UNKNOWN` y no se amplía la búsqueda.

La regla se construyó con metadatos de catálogo (CMR): identidad, fecha, huella, bandera de día y tamaño. El primer borrador usaba el 15 de febrero. Se cambió porque en 2016 Weissfluhjoch quedaba fuera de la huella según el cálculo plano del script. El 1 de febrero es una fecha en la que cada año de 2012 a 2017 tiene exactamente un granule diurno que cubre los diez dominios. Durante la exploración se vio el porcentaje de QA de tesela de un solo MCD43A2 (15-03-2017), que no está en la selección. No se consultaron valores de LST ni de albedo.

### Recongelación del 24-12-2026

La primera selección (huella `cba326b6…9920`) usaba discos de 1,5 km alrededor de los puntos de `src/pirineo_orografia.json`. Se midieron contra los límites de `docs/datos/innivacion/osm/` y **los nueve puntos caen fuera de su polígono**. La segunda columna es la parte del disco que quedaba dentro:

| Estación | Punto fuera por | Disco dentro | Celdas MODIS del límite |
|---|---:|---:|---:|
| Masella | 11 m | 35 % | 32 |
| La Molina | 306 m | 20 % | 24 |
| Grandvalira | 79 m | 17 % | 107 |
| Ordino Arcalís | 168 m | 23 % | 14 |
| Pal Arinsal | 604 m | 6 % | 19 |
| Font-Romeu | 1577 m | 0 % | 34 |
| Les Angles | 264 m | 23 % | 30 |
| Formiguères | 2825 m | 0 % | 11 |
| Porté-Puymorens | 815 m | 3 % | 17 |

Ahora se usa el polígono en todas. No se recurre a discos para las pequeñas porque volverían a medir terreno de fuera. Esta segunda selección tuvo la huella `1fbbf8d6…6a93`. Fechas y granules son **los mismos**: se comprobó de nuevo en CMR que cada huella contiene la caja completa de los diez dominios. El cambio se decidió solo con geometría, sin consultar valores ni QA.

Con la geometría de la órbita se estima que Formiguères (2,2 km²) tendrá unos 3 píxeles de LST, así que probablemente quedará `UNKNOWN` en esa línea. Ordino Arcalís y Porté-Puymorens rondan el mínimo. Si las tres quedaran por debajo, las otras seis tendrían que estar todas cubiertas.

El manifiesto y el recibo guardan, por dominio, el archivo del límite, su SHA-256, el identificador OSM, la fecha de consulta y la licencia. Si el archivo cambia, la ejecución falla. Límites: © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/1-0/).

### Historial de la regla de cobertura

Las tres versiones son del 24-12-2026, antes de descargar datos y sin mirar valores ni QA de los archivos elegidos. La exigencia a Weissfluhjoch no ha cambiado.

| Versión | Estaciones | Huella |
|---|---|---|
| Inicial | Media de las nueve ≥ 50 %; una sola con menos de 4 píxeles impedía aprobar la fecha | `cba326b6…9920` |
| Relajada | Media de las nueve ≥ 50 %; las de 1 a 3 píxeles sí entraban en la media | `1fbbf8d6…6a93` |
| **Final** | Media de las vistas ≥ 50 % **y** al menos 6 de 9 cubiertas; las no vistas no entran en la media | `17e6a518210357cce90ac22ac5e4045c736dad8ab87dbb7672bea8c9154f123a` |

La versión relajada llegó con los polígonos OSM, para que Formiguères no bloqueara todas las fechas de LST. La revisión independiente mostró que ablandaba el control:

| Ejemplo (con Weissfluhjoch cubierto) | Regla relajada | Regla final |
|---|---|---|
| 5 estaciones al 100 % y 4 al 0 % | media 56 %: aprobaba | 5 cubiertas de las 6 exigidas: **no aprueba** |
| 6 estaciones al 64 %, 2 al 0 % y una de 3 píxeles al 100 % | media 54 %: aprobaba | media 48 % sin la pequeña: **no aprueba** |

Las cifras del segundo ejemplo son una construcción propia para ilustrar el caso señalado. El primer ejemplo también aprobaba con la regla inicial si todas las estaciones tenían 4 píxeles. Exigir 6 de 9, dos tercios, es un criterio de diseño, no un umbral calibrado. Frente a la regla inicial, la final sigue siendo más permisiva en un punto: hasta tres estaciones pueden quedar sin ver.

## Contrato de decodificación

Fuente principal: metadatos oficiales de variables (UMM-Var) de la NASA, consultados el 24-12-2026 en `https://cmr.earthdata.nasa.gov/search/variables.umm_json`, asociados a las colecciones [VNP21](https://cmr.earthdata.nasa.gov/search/concepts/C2545314550-LPCLOUD.umm_json), [MCD43A3](https://cmr.earthdata.nasa.gov/search/concepts/C2278860820-LPCLOUD.umm_json) y [MCD43A2](https://cmr.earthdata.nasa.gov/search/concepts/C2343116525-LPCLOUD.umm_json).

| Campo | Regla | Estado |
|---|---|---|
| `LST` | × 0,02 K; relleno 0; válido 7500–65535 | CONFIRMADO (CMR) |
| `LST_err` | × 0,04 K; relleno 0 | CONFIRMADO (CMR) |
| `View_angle` | × 0,5°; relleno 255; válido 0–180 | CONFIRMADO (CMR) |
| `oceanpix` | 0 tierra, 1 agua, 2 agua interior | CONFIRMADO (CMR) |
| `QC` bits 0–1, 2–3 y 4–5 | calidad obligatoria, calidad L1B y nube; se exige 00 en los tres | PARCIAL: extractos de buscador |
| `QC` bits 6–15 | iteraciones, opacidad, MMD, precisión de emisividad y de LST; no deciden la admisión | PARCIAL: extractos de buscador |
| `Albedo_BSA_*`, `Albedo_WSA_*` | × 0,001; relleno 32767 | CONFIRMADO (CMR) |
| `BRDF_Albedo_Band_Mandatory_Quality_*` | 0 inversión completa; 1 inversión de magnitud; relleno 255. Se exige 0 | CONFIRMADO (CMR) |
| `BRDF_Albedo_Band_Quality_Band1–7` | 0 y 1 inversión completa; 2 y 3 magnitud; 4 relleno. Se exige 0 o 1 | CONFIRMADO (CMR) |
| `BRDF_Albedo_LandWaterType` | 1 tierra; se rechaza el resto | CONFIRMADO (CMR) |
| `Snow_BRDF_Albedo` | 0 sin nieve, 1 nieve, 255 relleno; se informa, no filtra | CONFIRMADO (CMR) |
| `BRDF_Albedo_ValidObs_*` | un bit por día; bit 0 = primer día; 0 = relleno | PARCIAL: CMR confirma tipo y relleno; el orden de bits, un extracto de buscador |
| `BRDF_Albedo_LocalSolarNoon` | ángulo cenital solar; válido hasta 90° | PARCIAL: CMR solo confirma significado y relleno |
| `BRDF_Albedo_Uncertainty` | × 0,001; relleno 32767 | Escala CONFIRMADA (CMR); significado PARCIAL |
| Ventana de 16 días, fecha del nombre = noveno | se comprueba en CMR y dentro de los archivos | CONFIRMADO (CMR) |

**Lo PARCIAL no se ha leído en el documento original.** `lpdaac.usgs.gov` respondió 503 y `www.earthdata.nasa.gov` 403 el 24-12-2026; LAADS no está abierto en el entorno. Los extractos proceden de la [guía VNP21 V2](https://lpdaac.usgs.gov/documents/1662/VNP21_User_Guide_V2.pdf), la [especificación de VNP21](https://ladsweb.modaps.eosdis.nasa.gov/filespec/VIIRS/1/VNP21) y la [de MCD43A2](https://ladsweb.modaps.eosdis.nasa.gov/filespec/MODIS/61/MCD43A2). Conviene leer sus tablas de bits antes de autorizar: las tres parejas de `QC` que filtran deciden qué fecha se elige. Los umbrales en kelvin de la precisión de LST difieren entre versiones, así que solo se conserva el código.

El primer intento leyó archivos reales de los tres productos sin errores de nombre, malla ni ventana. Si una escala o un relleno presentes contradicen la tabla, la lectura falla; si el atributo falta, se anota.

## Límites que no se deben perder

- **La selección favorece días despejados.** Además, la nieve confundida con nube puede excluir justo zonas nevadas. La fecha elegida no representa el invierno.
- **Una fecha puede aprobarse con hasta tres estaciones sin cubrir.** Quedan UNKNOWN y deben mostrarse así.
- **Solo vale el primer intento de cada ejecución.** Para revocar, `authorized` vuelve a `false`; reejecutar una ejecución antigua no descarga nada.

- `LST_err` es la estimación del propio algoritmo, no un error medido aquí.
- `BRDF_Albedo_Uncertainty` describe el muestreo angular de la inversión. **No es la incertidumbre del albedo**, que queda `UNKNOWN`.
- El albedo combina 16 días con más peso en el noveno: no es instantáneo. BSA y WSA son dos supuestos de iluminación, no el albedo real del momento.
- VNP21 aporta aquí el intervalo del granule (6 minutos), no la hora de cada píxel. En el borde de la pasada el píxel es mayor y algunas líneas vienen eliminadas; cuentan como ausencia.
- Un límite OSM describe el perímetro cartografiado, no la superficie nevada ni las pistas. Dentro se mezclan laderas, bosque y pistas, y un píxel con el centro dentro también recoge terreno de fuera.
- VNP21 terminó con S-NPP el 2 de noviembre de 2026: el piloto es histórico y no se puede prolongar con este producto.

## Autorizar y ejecutar

1. El titular revisa este documento y las tablas de bits.
2. Cambia en el manifiesto `"authorized": true` y rellena `"authorization_reference"` con el enlace a su decisión.
3. Las variables `GDRIVE_ARCHIVE` y `NASA_NATIVE_ACQUIRE` deben valer `activo`. La segunda también habilita `provider-nasa-native.yml`.
4. La fusión en `release/0.8.0-dev` lanza [`provider-nasa-surface.yml`](../.github/workflows/provider-nasa-surface.yml), que solo reacciona en push a cambios del manifiesto.

En la primera selección, el peor caso eran 12 archivos y unos 780 MB según CMR, con un tope de 128 MiB cada uno. Se para en cuanto una fecha cumple. Un fallo de red termina en `UNKNOWN`: sin reintento en la descarga y sin saltar a otra fecha. CMR no publica suma de control para estos granules; la integridad se apoya en el tamaño, la firma del formato y el SHA-256 propio calculado tras la descarga.

La restauración va en otro trabajo, sin credencial de NASA: lee solo de Drive, repite la decodificación y exige un recibo idéntico. Usa el mismo código, así que prueba la conservación y la repetibilidad, no una implementación independiente.
