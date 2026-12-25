# Puerta G5: revisión de calidad de vNext (#147)

> Tres agentes automáticos independientes de quien escribió el código revisaron `614b2748` el 25-12-2026, y otra vez `e26beca8` ya corregido: accesibilidad, acabado y comprensión, y rendimiento con servicios externos. **No son pruebas con personas ni con un móvil físico.** Las correcciones de abajo las hizo el autor.

## Decisión que se pide al titular

| Opción | Resultado de la revisión |
|---|---|
| **Sustituir la consola actual** | **No.** Faltan funciones imprescindibles y se romperían enlaces y la aplicación local |
| **Publicar aparte, como vista previa rotulada** | Primero solo «Hoy»: los arreglos cortos que faltaban en `e26beca8` ya están hechos y comprobados. El mapa, en un segundo paso |

**Propuesta:** no sustituir. Publicar primero «Hoy» como vista previa en una ruta nueva, con enlace a la consola, y pasar las funciones de la consola por partes.

## Criterios del issue

| Criterio | En `614b2748` | Tras las correcciones |
|---|---|---|
| WCAG 2.2 AA | No cumple: 13 criterios, uno de ellos descubierto en la segunda ronda | En `e26beca8` fallaban cinco, todos en el mapa y con arreglo corto; en `hoy.html`, ninguno conocido. Corregidos después y comprobados por el revisor, que encontró uno más: en pantallas de menos de 600 px de alto, el mapa tapaba los mandos de tiempo. Ese lo ha corregido y comprobado el autor. Falta un lector de pantalla real |
| Rendimiento en móvil | «Hoy» del mapa, 7,9 s con 4G lenta; `hoy.html`, 3,3 s | 5,3 s y 3,4 s en `e26beca8`; 4,2 s y 3,0 s en la versión final. **Falta un móvil físico** |
| Alternativa sin WebGL | Cumple | Cumple |
| Ningún servicio externo sin control | No: Google Fonts podía dejar la página en blanco | Resuelto después, por decisión del titular: las tipografías están en el repositorio y nadie más recibe la dirección IP |
| Documentación bilingüe | No: solo en español | README en inglés y resumen de este informe |

Medidas con Chromium sin tarjeta gráfica, 390 × 844, procesador ×4 más lento y red «4G lenta» de DevTools; mediana de 3 a 5 cargas. Mismos datos y tipografías servidas en local. Las midió el revisor, salvo la versión final, que la midió el autor con el mismo guion (3 cargas).

## Qué se ha corregido

| Hallazgo | Corrección |
|---|---|
| El mapa desaparecía con zoom del 200 % o en horizontal | Alto mínimo y página desplazable |
| La animación de Escenarios no se podía parar | Botón «Parar las líneas» |
| Mover el mapa exigía arrastrar | Elegir un punto lo centra, y hay un botón para volver a él |
| Foco poco visible sobre blanco, tapado por la barra o perdido al repintar | Color con contraste, margen de desplazamiento y repintado solo cuando algo cambia |
| Los cambios no se anunciaban | Zona de estado con hora, naturaleza, punto y vista |
| El foco del teclado sobre el mapa no se veía: el dibujo lo tapaba | Anillo por encima, comprobado con píxeles |
| La tarjeta del aviso tapaba la leyenda con el texto espaciado o en horizontal | Las dos en una misma columna |
| La tabla «Por días», añadida tras la primera ronda, daba «0,0 mm» de un domingo que el modelo solo cubría hasta las 11:00 | Cada día dice desde o hasta qué hora se conoce |
| Datos solo en el dibujo | Rumbo del viento, fase, presión y radar también en el panel |
| En móviles pequeños solo se veía el 20 % del mapa | Aviso y leyenda plegados a una línea que ya dice nivel y vigencia |
| Error con datos caducados en «Previsión» | Corregido y con prueba |
| «Hoy» callaba cuándo y cuánto cuando no se sabe la fase | Lo dice, y añade precipitación total y previsión por días |
| No se explicaba por qué faltaba la cota | «No llegaron los datos de la atmósfera en altura» |
| Dos modelos a la vez sin decirlo | Cada capa nombra el suyo y si es de respaldo |
| «No da nieve en 45 horas» mientras otro modelo daba precipitación después | Se dice siempre cuándo acaba el modelo y qué dan los demás después, también si discrepan |
| Los datos esperaban al relieve; sin estado de carga ni plazo | Descarga en paralelo, advertencia desde el primer momento y 25 s de plazo |
| Sin JavaScript no se explicaba nada | Aviso en dos idiomas con enlaces oficiales |

## Qué queda

- **Accesibilidad:** el eco de radar más débil contrasta poco en 3D (en 2D lleva un filo claro). El radar solo existe en el ejemplo.
- **Acabado:** en 3D con corte, las marcas de precipitación se deforman; en el ejemplo, el viento no lleva cifras.
- **Sin ver nunca:** lluvia, mezcla y nieve **reales** en el mapa. El único día con precipitación prevista, el motor publicó sin perfiles, y la fase quedó en «no se sabe» en los 10 puntos con 0,3 mm o más.
- **Vista previa pública:** el titular pidió prepararla el 25-12-2026, solo con «Hoy», en `/pirineo/hoy/`. Falta probarla en móviles reales.
- **Antes de sustituir la consola:** la tabla siguiente, las [condiciones científicas de G4](../G4/REVISION-CIENTIFICA.md) y sesiones con lector de pantalla y con personas.

## Lo que tiene la consola y el prototipo no

| Prioridad | Funciones |
|---|---|
| **Imprescindible** | Nieve nueva en cm a 24 y 72 h; plazo de 72 h y 10 días; comparación de modelos; parte de esquí; enlaces a todos los boletines de aludes («Hoy» solo enlaza el del país del punto); carreteras y puertos; tabla de cimas y collados; todos los avisos a la vez; Pirineo central; acceso a rutas y al resto de pantallas |
| **Útil** | Tabla de puntos y de estaciones; predicción de montaña de AEMET; perfil atmosférico; mapa de temperatura y elección de modelo; cronología de avisos; föhn, inversión y frío para producir nieve; conjunto de 15 días; trazabilidad de fuentes |
| **Aparte** | Forense, laboratorio, simuladores y satélite |

El prototipo aporta lo que la consola no tiene: una respuesta en una frase por punto, avisos ligados al punto, la naturaleza del dato a la vista, un mapa que se mueve y una línea de tiempo única.

## Riesgos de sustituir de golpe

- La consola usa `#esqui`, `#vigilancia` y otros fragmentos; el prototipo usa el fragmento para su estado. Los enlaces guardados dejarían de funcionar.
- La aplicación local sirve una lista cerrada de rutas, y el prototipo lee siempre los datos publicados en la web, no los propios.
- **Migración reversible:** ruta nueva con `noindex`; completar o descartar por escrito cada función; conservar la consola en su propia ruta; cambiar el índice con una sola opción de publicación que se pueda deshacer.

## Summary in English

Three independent automated agents reviewed vNext on 25 December 2026. They are not user tests, and no physical phone was used.

- **Replacing the current console: no.** Essential features are missing: snowfall in cm, the 72-hour and 10-day outlooks, model comparison, ski report, roads, summit tables, the central Pyrenees. Saved links and the local app would break.
- **A separate, clearly labelled public preview:** start with «Hoy» alone. The issues found in two rounds are now fixed, and a short final check confirmed it, except for one last fix checked only by the author: the map vanished at 200 % zoom, an animation could not be stopped, focus was lost, Google Fonts could leave the page blank, and the map waited for the terrain image before asking for data.
- **Still open:** a real phone, a real screen reader, and the scientific conditions of gate G4. Fonts are now hosted in this repository, so Google no longer receives the visitor's IP address.
- **Proposal:** do not replace the console. Publish the short answer page («Hoy») first, on a new route with a link to the console, and move features across one at a time.
