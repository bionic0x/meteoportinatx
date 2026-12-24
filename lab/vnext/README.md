# Prototipo vNext G2: el mapa como eje (#144)

Prototipo aislado de la dirección A con la pantalla «Hoy» en el móvil ([decisión](../../docs/ux-review/vNext/G1/README.md#registro-de-decisión-del-titular)). **No se publica en la web** y no cambia las consolas actuales.

**El relieve es real; toda la meteorología, las estaciones y los avisos son inventados.** No es una previsión ni un aviso.

## Verlo

```bash
python3 -m http.server 8765      # desde la raíz del repositorio
# http://localhost:8765/lab/vnext/                       motor propio
# http://localhost:8765/lab/vnext/?motor=maplibre        MapLibre 5.24.1
# http://localhost:8765/lab/vnext/?caso=desconocido      también error, relieve y ejecucion
```

`python3 scripts/build_vnext_preview.py --out <carpeta>` crea una copia autocontenida para enseñarla.

## «Hoy» con datos reales

`hoy.html` es la misma pantalla «Hoy», pero con lo que publica el motor del Pirineo. Lee `core.json` y `series.json` del sitio publicado con `public_fetch.js`; no usa credenciales, no escribe nada y **no está enlazada desde la web**. `python3 scripts/build_vnext_preview.py --out <carpeta> --hoy` guarda una copia recortada para enseñarla, que no se actualiza sola.

- **Dos modelos:** la precipitación y el viento salen de uno solo por punto (AROME; si no tiene datos, el siguiente de la lista del motor) y la cota de nieve, de los perfiles del motor, que son de ARPEGE. La pantalla lo dice. El plazo acaba donde acaba el modelo: con AROME, unas 45 horas. Cada bloque de 3 horas empieza una hora antes de su etiqueta, como lo suma el motor.
- **Lluvia, mezcla o nieve:** cota horaria del perfil que el motor asigna al punto (`core.perfil`: norte, sur, Aran y Pallars); en la divisoria, el de cota más baja en cada hora. Por encima de la cota de cuajado es nieve; entre la de copo y la de cuajado, mezcla. El 24-12-2026 la lectura por encima o por debajo de la cota de copo coincidió con `sobre_cota_copo` en los 46 puntos.
- **Se queda en «no se sabe»** si el punto está por debajo de una cota censurada por la superficie del modelo, si hay capa cálida o si el hielo de la nube es dudoso. Es frecuente en la vertiente norte: su perfil no ve por debajo de 2.282 m, así que en Les Angles (1.653 m) solo se sabrá cuando la cota quede por encima.
- **Lluvia engelante:** se dice que no se puede descartar si llueve con capa cálida o si el motor no lo sabe. El estado del motor no basta: depende de la lluvia de ARPEGE, que puede estar seco cuando AROME da precipitación. Se descarta con más de 2 °C previstos a la altitud del punto (supuesto).
- **Nieve en mm de agua:** el motor no publica centímetros por punto con AROME, y no se inventa la conversión. Lo que cae como mezcla no se suma. Por debajo de 0,3 mm cada 3 horas se dice «inapreciable», no cero.
- **Avisos oficiales:** los que trae el motor, con el nivel más alto primero. Solo se afirma que el punto está en la zona en Andorra, Ariège, Pyrénées-Orientales y Aran; en el resto se dice que no se sabe. Bourg-Madame es Francia aunque el motor la agrupe con la Cerdanya, y Camurac está en el Aude, que el motor no consulta. En el Puigmal, que es frontera, se miran los de los dos lados. Un aviso sin inicio o sin fin declarados se sigue mostrando. «Ningún aviso» exige una consulta de menos de 6 horas.
- **Medida:** estación a menos de 3 km y 200 m de desnivel, con su nombre y distancia; antes una reciente que una más cercana. Las de Meteociel no se usan: su posición es aproximada (en Targassonne se aparta casi 4 km de la oficial). El 24-12-2026 había estación en 18 de los 46 puntos, y en Font-Romeu no.
- **Generaciones:** si `core` y `series` empiezan a horas distintas no se usan. Dos generaciones de la misma hora no se pueden distinguir con lo que hoy se publica, ni las de horas distintas si el motor declara la previsión en caché.

Los límites de 6 horas, 3 km, 200 m y 2 °C son supuestos de este prototipo, sin validar.

## Lenguaje visual

La naturaleza del dato se lee por la textura; el color solo dice cuánto. El naranja queda reservado al aviso oficial y el blanco a la nieve prevista, además del relleno de las lecturas medidas.

| Naturaleza | Textura |
|---|---|
| Aviso oficial | Tarjeta blanca con marco naranja y contorno doble; discontinuo si no está en vigor a la hora elegida |
| Observado | Relleno macizo: celdas de radar sin suavizar, lecturas en píldora blanca |
| Pronóstico | Semitono: punto lleno para nieve, anillo para lluvia, aspa si no se sabe; flechas y líneas discontinuas |
| Diagnóstico experimental | Rayado fino: terreno sobre la cota de nieve |
| Desconocido | Trama gris y la palabra «Desconocido». Si una capa activa no tiene dato a la hora elegida, la trama cubre el mapa |

## Qué funciona

- Estado único del [contrato](../../docs/ux-review/vNext/CONTRATO-ESTADO-VISUAL.md) para mapa, línea de tiempo, inspector, corte y «Hoy», en `estado.js`, sin interfaz.
- Una sola línea de tiempo: observado cada 10 minutos con su hueco, corte visible y pronóstico cada 3 horas. La reproducción no cruza el corte.
- Una capa sin dato a la hora elegida lo dice, con la hora más próxima y su distancia. La medida de una estación no se arrastra a horas previstas.
- Una sola regla de nieve (`fase` en `estado.js`) para la frase de «Hoy», los totales, el gráfico, la línea de tiempo y el mapa. El mapa la aplica con la altitud del relieve en cada marca; el resto, con la del punto, y junto a un pueblo de valle pueden diferir. Con horas sin dato, el titular lo dice y los totales se marcan como mínimos.
- El aviso dice si está en vigor y, en «Hoy», si el punto queda fuera de la zona avisada.
- Datos de `core`, `dem` y `grid` con campos de los contratos y cargados con `src/public_fetch.js`, sin modificarlo: una sola generación.
- Español e inglés, teclado, movimiento reducido, equivalente del mapa en texto y enlace sin datos personales.

## MapLibre frente al motor propio

Mismos datos, capas y encuadre; solo cambia quién dibuja el relieve. Medido con `scripts/medir_vnext.cjs` ([datos](../../docs/datos/vnext/motores.json)): 3 repeticiones por caso.

| | Motor propio (canvas) | MapLibre 5.24.1 |
|---|---:|---:|
| Descarga añadida (gzip) | 0 kB (incluido en 35 kB de código) | 287 kB |
| Arranque del mapa, ordenador | 66–67 ms | 504–515 ms |
| Arranque del mapa, móvil emulado | 341–353 ms | 891–929 ms |
| Tiempo por fotograma al desplazar, ordenador | 17–27 ms | 31–51 ms |
| Tiempo por fotograma al desplazar, móvil emulado | 35–64 ms | 88–92 ms |
| Sin WebGL | Funciona | No funciona; el prototipo vuelve al motor propio |
| Relieve en 3D, teselas y rotación | No | Sí |

**Límite importante:** no había tarjeta gráfica y WebGL se dibujó por software, lo que perjudica a MapLibre. Los tiempos de descarga y arranque son indicativos; los de fotograma **no predicen** un móvil real.

El valor más alto de cada intervalo es con lluvia y nieve en pantalla: el semitono dibuja miles de marcas y es lo que más pesa en los dos motores. Agruparlas en un trazo o copiarlas de una imagen no lo mejoró aquí; hay que repetirlo con tarjeta gráfica.

### Frente a la consola actual

El mapa de la consola (`src/pirineo_app.html`) también es canvas 2D, pero de encuadre fijo: no se desplaza ni se acerca. La única operación común es **cambiar de hora** con la precipitación puesta, repintando toda la pantalla (mediana de 12 cambios):

| | Consola actual | Motor propio | MapLibre |
|---|---:|---:|---:|
| Ordenador | 120 ms | 65 ms | 68 ms |
| Móvil emulado | 992 ms | 201 ms | 206 ms |

La consola recalcula el sombreado de cada píxel del relieve en cada cambio; el prototipo lo lleva ya dibujado en una imagen. La consola usó una copia de los datos publicados y el prototipo los inventados, y los mapas no miden lo mismo (el del prototipo es mayor), así que el orden de magnitud vale más que la cifra. Entre el motor propio y MapLibre la diferencia es ruido: al repetirlo dio 248 y 240 ms. Toda la consola pesa 76 kB (gzip) y hace mucho más que el prototipo: su peso no es comparable.

**Propuesta para G3:** motor propio en 2D, por peso, arranque y funcionamiento sin WebGL, y MapLibre cargado solo al abrir el 3D. Hay que confirmarlo en móviles reales.

## Lo que falta o no se sabe

- **El motor del Pirineo no publica todo lo que esta pantalla necesita.** Faltan radar, presión, dirección del viento en rejilla, hora de la ejecución, contorno de los avisos (solo da el nombre o el código de la zona) y, sobre todo, la **cota de nieve horaria por punto o en rejilla**. Hoy publica 72 horas de cota para cuatro perfiles (norte, sur, Aran y Pallars, en `core.perfil`), y por punto solo ahora y el mínimo de 24 h. «Hoy» ya se apoya en ellos; el mapa y el corte de la vista Nieve necesitan la rejilla. Aquí todo eso va en `datos/extras.json` o en el aviso ficticio.
- **Horas de la precipitación:** el motor suma cada bloque de 3 horas desde una hora antes de la etiqueta (`acumulado.semantica`). «Hoy» con datos reales lo respeta; el mapa de ejemplo lo dibuja desde la etiqueta y G3 debe corregirlo.
- Cambiar de vista aplica las capas de esa vista y descarta las elegidas a mano. Previsión, Atmósfera y Nieve saltan al primer paso previsto si se estaba en lo observado; «Ahora» vuelve a la última observación.
- CE-05 solo enseña el mensaje de ejecución nueva; no simula la llegada durante la reproducción.
- Portinatx, Forense y SEPI no tienen contenido. La vista Atmósfera no tiene niveles de presión ni perfil: CE-01 se cumple para foco y para la hora prevista, no para 700 hPa.
- CE-07 y CE-11 son de 3D y escenarios (G3). CE-10 lo cubre `public_fetch.js` con sus propias pruebas.
- Sin probar: lector de pantalla real, dispositivo físico, lectura al sol, `forced-colors`, daltonismo y personas usuarias.
- En pantallas de 320 px, la tarjeta del aviso y la leyenda tapan buena parte del mapa.
- La cota de nieve del ejemplo es una regla simple para tener algo que dibujar, no el cálculo del motor.

## Regenerar los datos

`python3 scripts/build_vnext_fixture.py` (necesita Pillow y numpy). El relieve sale de `lab/terrain`: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, proporcionado en el marco de COPERNICUS por la UE y la ESA. Tipografías de Google Fonts, como en las consolas.
