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
| Descarga añadida (gzip) | 0 kB (incluido en 30 kB de código) | 287 kB |
| Arranque del mapa, ordenador | 64–68 ms | 541–555 ms |
| Arranque del mapa, móvil emulado | 339–364 ms | 990–1.050 ms |
| Tiempo por fotograma al desplazar, ordenador | 17–28 ms | 31–50 ms |
| Tiempo por fotograma al desplazar, móvil emulado | 34–70 ms | 98–102 ms |
| Sin WebGL | Funciona | No funciona; el prototipo vuelve al motor propio |
| Relieve en 3D, teselas y rotación | No | Sí |

**Límite importante:** no había tarjeta gráfica y WebGL se dibujó por software, lo que perjudica a MapLibre. Los tiempos de descarga y arranque son indicativos; los de fotograma **no predicen** un móvil real. El motor propio usa canvas 2D, como el mapa de la consola actual (`src/pirineo_app.html`), pero es código nuevo: no se ha medido la consola.

El valor más alto de cada intervalo es con lluvia y nieve en pantalla: el semitono dibuja miles de marcas y es lo que más pesa en los dos motores. Agruparlas en un trazo o copiarlas de una imagen no lo mejoró aquí; hay que repetirlo con tarjeta gráfica.

**Propuesta para G3:** motor propio en 2D, por peso, arranque y funcionamiento sin WebGL, y MapLibre cargado solo al abrir el 3D. Hay que confirmarlo en móviles reales.

## Lo que falta o no se sabe

- **El motor del Pirineo no publica todo lo que esta pantalla necesita.** Faltan radar, presión, dirección del viento en rejilla, hora de la ejecución, contorno de los avisos (solo da el nombre o el código de la zona) y, sobre todo, la **cota de nieve horaria por punto o en rejilla**. Hoy publica 72 horas de cota para dos perfiles, vertiente norte y sur (`core.perfil`), y por punto solo ahora y el mínimo de 24 h. «Hoy» y su gráfico podrían apoyarse en el perfil de la vertiente de cada punto; el mapa y el corte de la vista Nieve necesitan la rejilla. Aquí todo eso va en `datos/extras.json` o en el aviso ficticio.
- **Horas de la precipitación:** el motor suma cada bloque de 3 horas desde una hora antes de la etiqueta (`acumulado.semantica`). El prototipo lo dibuja desde la etiqueta; G3 debe corregirlo.
- Cambiar de vista aplica las capas de esa vista y descarta las elegidas a mano. Previsión, Atmósfera y Nieve saltan al primer paso previsto si se estaba en lo observado; «Ahora» vuelve a la última observación.
- CE-05 solo enseña el mensaje de ejecución nueva; no simula la llegada durante la reproducción.
- Portinatx, Forense y SEPI no tienen contenido. La vista Atmósfera no tiene niveles de presión ni perfil: CE-01 se cumple para foco y para la hora prevista, no para 700 hPa.
- CE-07 y CE-11 son de 3D y escenarios (G3). CE-10 lo cubre `public_fetch.js` con sus propias pruebas.
- Sin probar: lector de pantalla real, dispositivo físico, lectura al sol, `forced-colors`, daltonismo y personas usuarias.
- En pantallas de 320 px, la tarjeta del aviso y la leyenda tapan buena parte del mapa.
- La cota de nieve del ejemplo es una regla simple para tener algo que dibujar, no el cálculo del motor.

## Regenerar los datos

`python3 scripts/build_vnext_fixture.py` (necesita Pillow y numpy). El relieve sale de `lab/terrain`: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, proporcionado en el marco de COPERNICUS por la UE y la ESA. Tipografías de Google Fonts, como en las consolas.
