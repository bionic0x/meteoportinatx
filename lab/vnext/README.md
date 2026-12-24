# Prototipo vNext G2: el mapa como eje (#144)

Prototipo aislado de la dirección A con la pantalla «Hoy» en el móvil ([decisión](../../docs/ux-review/vNext/G1/README.md#registro-de-decisión-del-titular)). **No se publica en la web** y no cambia las consolas actuales.

**El relieve es real; toda la meteorología, las estaciones y los avisos son inventados.** No es una previsión ni un aviso.

## Verlo

```bash
python3 -m http.server 8765      # desde la raíz del repositorio
# http://localhost:8765/lab/vnext/                       motor propio
# http://localhost:8765/lab/vnext/?motor=maplibre        MapLibre 5.24.1
# http://localhost:8765/lab/vnext/?caso=desconocido      también error y ejecucion
```

`python3 scripts/build_vnext_preview.py --out <carpeta>` crea una copia autocontenida para enseñarla.

## Lenguaje visual

La naturaleza del dato se lee por la textura; el color solo dice cuánto. El naranja queda reservado al aviso oficial y el blanco a la nieve prevista, además del relleno de las lecturas medidas.

| Naturaleza | Textura |
|---|---|
| Aviso oficial | Tarjeta blanca con marco naranja y contorno doble; discontinuo si no está en vigor a la hora elegida |
| Observado | Relleno macizo: celdas de radar sin suavizar, lecturas en píldora blanca |
| Pronóstico | Semitono de puntos (más grande, más precipitación), flechas y líneas discontinuas |
| Diagnóstico experimental | Rayado fino: terreno sobre la cota de nieve |
| Desconocido | Trama gris y la palabra «Desconocido»; nunca un hueco limpio ni un cero |

## Qué funciona

- Estado único del [contrato](../../docs/ux-review/vNext/CONTRATO-ESTADO-VISUAL.md) para mapa, línea de tiempo, inspector, corte y «Hoy», en `estado.js`, sin interfaz.
- Una sola línea de tiempo: observado cada 10 minutos con su hueco, corte visible y pronóstico cada 3 horas. La reproducción no cruza el corte.
- Una capa sin dato a la hora elegida lo dice, con la hora más próxima y su distancia. La medida de una estación no se arrastra a horas previstas.
- Datos de `core`, `dem` y `grid` con la forma de los contratos y cargados con `src/public_fetch.js`, sin modificarlo: una sola generación.
- Español e inglés, teclado, movimiento reducido, equivalente del mapa en texto y enlace sin datos personales.

## MapLibre frente al motor propio

Mismos datos, capas y encuadre; solo cambia quién dibuja el relieve. Medido con `scripts/medir_vnext.cjs` ([datos](../../docs/datos/vnext/motores.json)): 3 repeticiones por caso.

| | Motor propio (canvas) | MapLibre 5.24.1 |
|---|---:|---:|
| Descarga añadida (gzip) | 0 kB (incluido en 27 kB de código) | 287 kB |
| Arranque del mapa, ordenador | 68–73 ms | 546–609 ms |
| Arranque del mapa, móvil emulado | 381–415 ms | 1.051–1.160 ms |
| Tiempo por fotograma al desplazar, ordenador | 17 ms | 34–43 ms |
| Tiempo por fotograma al desplazar, móvil emulado | 39–48 ms | 98–106 ms |
| Sin WebGL | Funciona | No funciona; el prototipo vuelve al motor propio |
| Relieve en 3D, teselas y rotación | No | Sí |

**Límite importante:** no había tarjeta gráfica y WebGL se dibujó por software, lo que perjudica a MapLibre. Los tiempos de descarga y arranque son indicativos; los de fotograma **no predicen** un móvil real. El motor propio usa canvas 2D, como el mapa de la consola actual (`src/pirineo_app.html`), pero es código nuevo: no se ha medido la consola.

**Propuesta para G3:** motor propio en 2D, por peso, arranque y funcionamiento sin WebGL, y MapLibre cargado solo al abrir el 3D. Hay que confirmarlo en móviles reales.

## Lo que falta o no se sabe

- **El motor del Pirineo no publica radar, presión ni dirección del viento en rejilla.** Aquí van en `datos/extras.json`, fuera del contrato. Sin ellos, esas capas no podrían existir en producción.
- Portinatx, Forense y SEPI no tienen contenido. La vista Atmósfera no tiene niveles de presión ni perfil: CE-01 se cumple para foco y hora, no para 700 hPa.
- CE-07 y CE-11 son de 3D y escenarios (G3). CE-10 lo cubre `public_fetch.js` con sus propias pruebas.
- Sin probar: lector de pantalla real, dispositivo físico, lectura al sol, `forced-colors`, daltonismo y personas usuarias.
- La cota de nieve del ejemplo es una regla simple para tener algo que dibujar, no el cálculo del motor.

## Regenerar los datos

`python3 scripts/build_vnext_fixture.py` (necesita Pillow y numpy). El relieve sale de `lab/terrain`: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 y © Airbus Defence and Space GmbH 2014-2018, proporcionado en el marco de COPERNICUS por la UE y la ESA. Tipografías de Google Fonts, como en las consolas.
