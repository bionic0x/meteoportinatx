# Prototipo vNext: el mapa como eje (#144) y relieve 3D con animación (#145)

[English](README.en.md)

Prototipo aislado de la dirección A con la pantalla «Hoy» en el móvil ([decisión](../../docs/ux-review/vNext/G1/README.md#registro-de-decisión-del-titular)). **De todo esto, la web solo lleva «Hoy» con datos reales**, como vista previa en [`/pirineo/hoy/`](https://bionic0x.github.io/meteoportinatx/pirineo/hoy/). El mapa y los datos inventados no se publican, y las consolas no cambian.

**El relieve es real; sin `?reales`, toda la meteorología, las estaciones y los avisos son inventados.** No es una previsión ni un aviso. La [revisión de calidad de G5](../../docs/ux-review/vNext/G5/INFORME-QA.md) recomienda no sustituir la consola.

## Verlo

```bash
python3 -m http.server 8765      # desde la raíz del repositorio
# http://localhost:8765/lab/vnext/                       motor propio
# http://localhost:8765/lab/vnext/?motor=maplibre        MapLibre 5.24.1
# http://localhost:8765/lab/vnext/?caso=desconocido      también error, relieve, ejecucion, ejecucion_tarde y sin3d
# http://localhost:8765/lab/vnext/?reales                el mapa con lo que publica el motor
# http://localhost:8765/lab/vnext/?3d                    abre con el relieve 3D
```

`python3 scripts/build_vnext_preview.py --out <carpeta>` crea una copia autocontenida para enseñarla; con `--mapa`, la del mapa con datos reales, y con `--hoy`, la de «Hoy».

## «Hoy» con datos reales

`hoy.html` es la misma pantalla «Hoy», pero con lo que publica el motor del Pirineo. Lee `core.json` y `series.json` del sitio publicado con `public_fetch.js`; no usa credenciales y no escribe nada. `scripts/build_site.py` la publica en `/pirineo/hoy/` junto a la consola y leyendo la copia de los datos publicada en Pages (no el servidor de Render, que la consola puede usar), con una política que solo le deja hablar con su propia web. **Ninguna página la enlaza** y pide a los buscadores que no la indexen. Si falla al montarse, la web sale sin ella. `python3 scripts/build_vnext_preview.py --out <carpeta> --hoy` guarda una copia recortada para enseñarla, que no se actualiza sola.

- **Dos modelos:** la precipitación y el viento salen de uno solo por punto (AROME; si no tiene datos, el siguiente de la lista del motor) y la cota de nieve, de los perfiles del motor, que son de ARPEGE. La pantalla lo dice. El plazo acaba donde acaba el modelo: con AROME, unas 45 horas. Cada bloque de 3 horas empieza una hora antes de su etiqueta, como lo suma el motor.
- **Lluvia, mezcla o nieve:** cota horaria del perfil que el motor asigna al punto (`core.perfil`: norte, sur, Aran y Pallars); en la divisoria, el de cota más baja en cada hora. Por encima de la cota de cuajado es nieve; entre la de copo y la de cuajado, mezcla. El 24-12-2026 la lectura por encima o por debajo de la cota de copo coincidió con `sobre_cota_copo` en los 46 puntos.
- **Se queda en «no se sabe»** si el punto está por debajo de una cota censurada por la superficie del modelo, si hay capa cálida o si el hielo de la nube es dudoso. Es frecuente en la vertiente norte: su perfil no ve por debajo de 2.282 m, así que en Les Angles (1.653 m) solo se sabrá cuando la cota quede por encima.
- **Lluvia engelante:** se dice que no se puede descartar si llueve con capa cálida o si el motor no lo sabe. El estado del motor no basta: depende de la lluvia de ARPEGE, que puede estar seco cuando AROME da precipitación. Se descarta con más de 2 °C previstos a la altitud del punto (supuesto).
- **Nieve en mm de agua:** el motor no publica centímetros por punto con AROME, y no se inventa la conversión. Lo que cae como mezcla no se suma. Por debajo de 0,3 mm cada 3 horas se dice «inapreciable», no cero.
- **Avisos oficiales:** los que trae el motor, con el nivel más alto primero. Solo se afirma que el punto está en la zona en Andorra, Ariège, Pyrénées-Orientales y Aran; en el resto se dice que no se sabe. Bourg-Madame es Francia aunque el motor la agrupe con la Cerdanya, y Camurac está en el Aude, que el motor no consulta. En el Puigmal, que es frontera, se miran los de los dos lados. Un aviso sin inicio o sin fin declarados se sigue mostrando. «Ningún aviso» exige una consulta de menos de 6 horas.
- **Medida:** estación a menos de 3 km y 200 m de desnivel, con su nombre y distancia; antes una reciente que una más cercana. Las de Meteociel no se usan: su posición es aproximada (en Targassonne se aparta casi 4 km de la oficial). El 24-12-2026 había estación en 18 de los 46 puntos, y en Font-Romeu no.
- **Generaciones:** si `core` y `series` empiezan a horas distintas no se usan. Dos generaciones de la misma hora no se pueden distinguir con lo que hoy se publica, ni las de horas distintas si el motor declara la previsión en caché.

Los límites de 6 horas, 3 km, 200 m y 2 °C son supuestos de este prototipo, sin validar.

## El mapa con datos reales (G4)

`index.html?reales` usa `core`, `grid` y `series` publicados, en una sola descarga por dominio (`public_fetch.js`). Si falta una parte o empiezan a horas distintas no se pinta nada, y nunca se enseña el ejemplo en su lugar. No hay rutas GPX, cookies ni almacenamiento local. **Terceros:** los datos y las tipografías vienen de la propia web, en GitHub Pages; las tipografías se piden después de pintar, así que no bloquean la página. El enlace compartido lleva el punto elegido; si es un sitio libre, con unos 100 m de precisión.

| En el mapa | De dónde sale |
|---|---|
| Lluvia y rachas | Malla con un valor de AROME HD cada 5 km (una muestra, no una media), interpolada entre nodos. Si el motor usa una de respaldo (el 25-12-2026, ICON-EU cada 0,08°), la pantalla nombra el modelo y avisa de que el mapa y el punto pueden no coincidir; fuera de ella, sin dato. La racha es la de esa hora, no la máxima de las tres |
| Lluvia, mezcla o nieve | La misma regla que «Hoy», con la altitud del relieve y el perfil del pueblo o estación más próximo **de la misma cuenca**, hasta 12 km (supuesto). Las cuencas se calculan con el relieve; en la del Segre, el motor da a Porté el perfil norte y el mapa lo respeta a su alrededor. Donde cambia el perfil, o no hay punto cercano, no se sabe |
| Dirección del viento | Solo en los puntos con nombre: el motor no la publica en malla |
| Estaciones | Las que representan a un punto, con las reglas de «Hoy» |
| Avisos oficiales | Los del punto elegido, siempre «ahora» y sin contorno: el motor da el nombre de la zona |
| Radar, presión | **No se publican para el Pirineo.** Se dice en la lista de capas y en la leyenda |

- **Inspector:** en un punto con nombre salen sus propios valores, los mismos que en «Hoy»; en otro sitio, los de la malla. Ahí la temperatura solo se da si la malla está a menos de 200 m de desnivel (supuesto).
- **Bajo un perfil que no ve más abajo** el mapa se queda en «no se sabe»; si las tres horas no coinciden puede callar donde «Hoy» dice mezcla. Nunca afirma algo distinto.
- **El perfil viene de lejos:** la columna de ARPEGE queda a 19 km de mediana y hasta 44. Con las cotas del 25-12-2026, 100 m de error cambiarían la fase en el 18 % de lo que el mapa afirma. El límite dibujado es más fino que lo que se sabe.
- **Revisión científica:** [informe y respuesta](../../docs/ux-review/vNext/G4/REVISION-CIENTIFICA.md). Defendible con condiciones; la hizo un agente automático, no una persona experta.
- **Pasadas 6 horas del cálculo** (supuesto) el mapa y la línea de tiempo dejan de pintarlo; cuenta la parte más vieja. El panel conserva los valores con su antigüedad.
- **Si el motor publica sin perfiles** (pasó el 25-12-2026: el proveedor cortó por cuota), no hay cota en ningún sitio. La página lo explica y da cuándo y cuánta precipitación se espera, sin decir si será lluvia o nieve.
- **Cuando acaba el modelo del punto** y el siguiente da precipitación después, «Hoy» lo dice, sin sumarla ni ponerle fase. También avisa si el modelo del punto sale seco y otro da 1 mm o más (supuesto) en el mismo plazo.
- **Carga:** los datos no esperan al relieve, y en el móvil el mapa se calcula al abrirlo. Si en 25 s (supuesto) no han llegado, se ofrece reintentar.
- **Hora de la ejecución:** el motor no la publica; se dice la hora del cálculo.
- La línea de tiempo empieza en el primer bloque posterior al cálculo: el que está en curso solo se ve en «Hoy». La página no descarga sola un cálculo nuevo.

## Lenguaje visual

La naturaleza del dato se lee por la textura; el color solo dice cuánto. El naranja queda reservado al aviso oficial y el blanco a la nieve prevista, además del relleno de las lecturas medidas.

| Naturaleza | Textura |
|---|---|
| Aviso oficial | Tarjeta blanca con marco naranja y contorno doble; discontinuo si no está en vigor a la hora elegida |
| Observado | Relleno macizo: celdas de radar sin suavizar, lecturas en píldora blanca |
| Pronóstico | Semitono: punto lleno para nieve, anillo para lluvia, aspa si no se sabe cuál, mayor cuanto más llueve, y raya si no hay dato; flechas y líneas discontinuas |
| Diagnóstico experimental | Rayado fino: terreno sobre la cota de nieve |
| Interpolado | Solo mientras se reproduce: rótulo «Interpolado», las dos horas de las que sale y una aguja discontinua entre ellas |
| Escenario esquemático | Relieve en azul de plano, trazo de tiza y tarjeta con borde discontinuo: «Escenario esquemático, no es previsión» |
| Desconocido | Trama gris y la palabra «Desconocido». Si una capa activa no tiene dato a la hora elegida, la trama cubre el mapa |

## Qué funciona

- Estado único del [contrato](../../docs/ux-review/vNext/CONTRATO-ESTADO-VISUAL.md) para mapa, línea de tiempo, inspector, corte y «Hoy», en `estado.js`, sin interfaz.
- Una sola línea de tiempo: observado cada 10 minutos con su hueco, corte visible y pronóstico cada 3 horas. La reproducción no cruza el corte. La precipitación dice el intervalo que suma: desde una hora antes de la etiqueta hasta dos después, como el motor.
- Una capa sin dato a la hora elegida lo dice, con la hora más próxima y su distancia. La medida de una estación no se arrastra a horas previstas.
- Una sola regla de nieve (`fase` en `estado.js`) para la frase de «Hoy», los totales, el gráfico, la línea de tiempo y el mapa. El mapa la aplica con la altitud del relieve en cada marca; el resto, con la del punto, y junto a un pueblo de valle pueden diferir. Con horas sin dato, el titular lo dice y los totales se marcan como mínimos.
- El aviso dice si está en vigor y, en «Hoy», si el punto queda fuera de la zona avisada.
- Datos de `core`, `dem` y `grid` con campos de los contratos y cargados con `src/public_fetch.js`, sin modificarlo: una sola generación.
- Español e inglés, teclado, movimiento reducido, equivalente del mapa en texto y enlace sin datos personales.

## MapLibre frente al motor propio

Mismos datos, capas y encuadre; solo cambia quién dibuja el relieve. Medido con `scripts/medir_vnext.cjs` ([datos](../../docs/datos/vnext/motores.json)): 3 repeticiones por caso.

| | Motor propio (canvas) | MapLibre 5.24.1 |
|---|---:|---:|
| Descarga añadida (gzip) | 0 kB (va en el código propio: 35 kB en G2, unos 80 en G5) | 287 kB |
| Arranque del mapa, ordenador | 66–67 ms | 504–515 ms |
| Arranque del mapa, móvil emulado | 341–353 ms | 891–929 ms |
| Tiempo por fotograma al desplazar, ordenador | 17–27 ms | 31–51 ms |
| Tiempo por fotograma al desplazar, móvil emulado | 35–64 ms | 88–92 ms |
| Sin WebGL | Funciona | No funciona; el prototipo vuelve al motor propio |

**Límite importante:** no había tarjeta gráfica y WebGL se dibujó por software, lo que perjudica a MapLibre. Los tiempos de descarga y arranque son indicativos; los de fotograma **no predicen** un móvil real.

El valor más alto de cada intervalo es con lluvia y nieve en pantalla: el semitono dibuja miles de marcas y es lo que más pesa en los dos motores. Agruparlas en un trazo o copiarlas de una imagen no lo mejoró aquí; hay que repetirlo con tarjeta gráfica.

### Frente a la consola actual

El mapa de la consola (`src/pirineo_app.html`) también es canvas 2D, pero de encuadre fijo: no se desplaza ni se acerca. La única operación común es **cambiar de hora** con la precipitación puesta, repintando toda la pantalla (mediana de 12 cambios):

| | Consola actual | Motor propio | MapLibre |
|---|---:|---:|---:|
| Ordenador | 120 ms | 65 ms | 68 ms |
| Móvil emulado | 992 ms | 201 ms | 206 ms |

La consola recalcula el sombreado de cada píxel del relieve en cada cambio; el prototipo lo lleva ya dibujado en una imagen. La consola usó una copia de los datos publicados y el prototipo los inventados, y los mapas no miden lo mismo (el del prototipo es mayor), así que el orden de magnitud vale más que la cifra. Entre el motor propio y MapLibre la diferencia es ruido: al repetirlo dio 248 y 240 ms. Toda la consola pesa unos 83 kB (gzip; `motores.json` dice 76 porque omite `pirineo_asi.js`) y hace mucho más que el prototipo: su peso no es comparable.

**En G3** la propuesta de cargar MapLibre para el 3D se midió y se descartó: ver la comparación de abajo.

## Relieve 3D y animación (G3)

El botón «3D» cambia el dibujo, no el estado: foco, hora, capas y corte siguen igual al ir y volver. Nada del 3D se descarga hasta pulsarlo, salvo su código (12 kB).

- **Terreno por teselas y niveles de detalle:** las de `lab/terrain` (z 8 a 10), decodificadas en el navegador. La vista general pide unos 1,3 MB; acercarse, hasta 4,5 MB. El DEM original de 337 MB no sale del laboratorio.
- **Capas sobre el terreno:** radar, cota de nieve, precipitación, aviso oficial y zonas sin cobertura, con las mismas texturas y reglas que en el mapa. La fase de la precipitación se decide en cada marca con la altitud de la tesela. El mapa 2D usa otro relieve, más grueso (cada 500 m): los dos se apartan 37 m de mediana y por eso la fase difiere en torno al 3 % de los puntos con precipitación, junto a la cota. Viento y presión flotan encima; no son un nivel de presión real, porque los datos de ejemplo son de superficie.
- **Corte:** abre el bloque por la línea elegida y levanta una cortina hasta 4.500 m con la cota de nieve. Las altitudes rotuladas son las reales.
- **Exageración** 1×, 1,5× o 2×, siempre a la vista como «solo visual». No cambia ninguna altitud leída ni la fase de la nieve.
- **Mandos:** arrastrar desplaza; botón derecho, Ctrl o Mayúsculas giran e inclinan; dos dedos en pantalla táctil; Mayúsculas y flechas en el teclado; y botones para todo. Una flecha marca el norte. La cámara se conserva al ir al mapa y volver.

**Reproducción.** Qué se ve en cada tipo de fotograma:

| Tramo | Qué hace |
|---|---|
| Observado | Pasa de una medida a la siguiente, sin transición. El hueco de las 17:30 se detiene, velado y rotulado como desconocido |
| Observado → pronóstico | No se cruza: la reproducción acaba en la última medida |
| Pronóstico | Se detiene en cada hora con dato. Entre dos horas contiguas de la misma ejecución, una transición rotulada «Interpolado» en la línea de tiempo, la leyenda y la lista de capas. El inspector sigue en la hora con dato |
| Falta un valor en una de las dos horas | Falta también durante la transición; si falta la capa entera, no hay transición |
| Escenarios | Sin línea de tiempo, hora, modelo, valores ni aviso oficial |

Tocar la hora o la vista durante la reproducción la para; tocar las capas corta la transición. Si llega otra ejecución a mitad se avisa y se sigue con la que se estaba viendo. Con movimiento reducido no hay transiciones, los escenarios están quietos y nada arranca solo; en ningún caso hay reproducción automática.

**Escenarios.** Dos dibujos a mano del aire frente a la sierra (GEO-07b): se bloquea o pasa por encima. No salen de ningún cálculo y no se atribuyen a ningún día. No hay frentes ni advección de ecos.

**Sin 3D.** El mapa sigue delante mientras carga el relieve. Si no hay WebGL 2, las teselas fallan o tardan más de 12 s (supuesto), o el navegador retira el contexto, se vuelve al mapa con el mismo estado y se explica. El corte del terreno del panel y el alzado de los escenarios no necesitan WebGL.

### Motor propio, MapLibre o Three.js

Misma zona, teselas, textura, cámara y precipitación (`scripts/medir_vnext_3d.cjs`, [datos](../../docs/datos/vnext/motores3d.json)); medianas de 3 aperturas, 24 giros y 15 cambios de hora:

| | Propio, tal cual | Propio, resolución completa | MapLibre 5.24.1 | Three.js 0.180 |
|---|---:|---:|---:|---:|
| Código añadido (gzip) | 12 kB | 12 kB | 287 kB | 180 kB, más el código propio de teselas |
| Teselas de la vista general | 1,3 MB | 1,3 MB | 0,3–0,6 MB | 3,2 MB, sin niveles de detalle en esta prueba |
| Abrir, ordenador / móvil emulado | 1.311 / 1.903 ms | 656 / 1.906 ms | 769 / 3.754 ms | 626 / 1.575 ms |
| Girar un paso, ordenador / móvil emulado | 84 / 261 ms | 165 / 376 ms | 105 / 558 ms | 250 / 532 ms |
| Cambiar de hora, ordenador / móvil emulado | 85 / 277 ms | 155 / 389 ms | 232 / 1.104 ms | 283 / 663 ms |

**Compárese la segunda columna con las otras dos.** «Tal cual» baja a media resolución cuando el equipo no llega a unos 15 fotogramas por segundo, al moverse y al encadenar cambios de hora, y recupera la nitidez al parar; los otros motores no lo hacen. A igual resolución, girar en el ordenador es más lento que en MapLibre.

**No predice la fluidez en un aparato real:** no había tarjeta gráfica y todo WebGL se dibujó por software.

**Elección: motor propio.** Por peso, y sobre todo porque la honestidad de las capas depende de controlarlas: el velo de lo desconocido, las aspas de la fase sin saber y el corte se calculan en cada píxel del terreno. En MapLibre una capa propia se pega como imagen; al cambiar de hora, durante las pruebas, parte del terreno conservó la hora anterior hasta forzar el repintado de la capa, y no trae corte del terreno. A cambio, el código 3D es nuestro y hay que mantenerlo: unas 290 líneas densas. CesiumJS no se midió; el issue pedía Cesium o Three.js. Si un móvil real lo contradice, la interfaz común permite cambiar de motor.

## Lo que falta o no se sabe

- **El motor del Pirineo no publica todo lo que esta pantalla necesita.** Faltan radar, presión, dirección del viento en rejilla, hora de la ejecución, contorno de los avisos (solo da el nombre o el código de la zona) y, sobre todo, la **cota de nieve horaria por punto o en rejilla**. Hoy publica 72 horas de cota para cuatro perfiles (norte, sur, Aran y Pallars, en `core.perfil`), y por punto solo ahora y el mínimo de 24 h. «Hoy» ya se apoya en ellos; el mapa y el corte de la vista Nieve necesitan la rejilla. Aquí todo eso va en `datos/extras.json` o en el aviso ficticio.
- **El 3D no se ha probado con tarjeta gráfica ni en un móvil físico.** Tampoco la memoria que ocupa ni el gasto de batería.
- Cambiar de vista aplica las capas de esa vista y descarta las elegidas a mano. Previsión, Atmósfera y Nieve saltan al primer paso previsto si se estaba en lo observado; «Ahora» vuelve a la última observación.
- CE-05 se simula con `?caso=ejecucion_tarde`: el aviso llega a mitad de la reproducción, pero no hay una segunda ejecución de ejemplo que cargar.
- Portinatx no tiene contenido; Forense y SEPI se han quitado de la barra hasta que lo tengan, y Atmósfera no sale con datos reales. La vista Atmósfera no tiene niveles de presión ni perfil: CE-01 se cumple para foco y para la hora prevista, no para 700 hPa.
- El enlace no guarda la cámara ni si se estaba en 3D: el contrato no lo incluye entre las claves permitidas. CE-10 lo cubre `public_fetch.js` con sus propias pruebas.
- Sin probar: lector de pantalla real, dispositivo físico, lectura al sol, daltonismo y personas usuarias.
- En el móvil, el aviso y la leyenda se pliegan a una línea; al abrir uno se cierra el otro. Con poca altura (zoom del 200 %, móvil en horizontal) la página se desplaza.
- La cota de nieve del ejemplo es una regla simple para tener algo que dibujar, no el cálculo del motor.

## Regenerar los datos

`python3 scripts/build_vnext_fixture.py` (necesita Pillow y numpy). El relieve sale de `lab/terrain`: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, proporcionado en el marco de COPERNICUS por la UE y la ESA. Tipografías en `tipos/`: Public Sans, Saira Condensed e IBM Plex Mono, subconjunto latino sin modificar de los paquetes Fontsource 6.0.0, con licencia SIL OFL 1.1 (textos en la misma carpeta). Las consolas siguen pidiéndolas a Google.
