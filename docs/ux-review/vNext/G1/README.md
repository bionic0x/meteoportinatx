# G1 · Tres direcciones visuales (issue #143, épica #77)

**Estado: DECIDIDA por el titular.** Dirección A el 17-12-2026, confirmada el 24-12-2026 con un ajuste para móvil. Ver [Registro de decisión](#registro-de-decisión-del-titular).

Las tres maquetas son **estáticas, de un solo archivo y con datos SINTÉTICOS etiquetados**: no son una previsión, no consumen datos reales y no son un aviso oficial ni sustituyen a AEMET, Protección Civil, Meteocat, SMA ni Météo-France. Todo lo que dicen sobre comprensión de usuarios es **SUPUESTO** (no hay usuarios reales investigados).

| | **A · Mesa de trabajo** | **B · Hoy primero** | **C · Lámina cartográfica** |
|---|---|---|---|
| Ficha / maqueta | [md](direccion-A-mesa-de-trabajo.md) · [html](direccion-A-mesa-de-trabajo.html) | [md](direccion-B-hoy-primero.md) · [html](direccion-B-hoy-primero.html) | [md](direccion-C-lamina-cartografica.md) · [html](direccion-C-lamina-cartografica.html) |
| Eje | El mapa a pantalla completa, con línea de tiempo, capas e inspector | Una pantalla de respuesta por territorio; mapa y vistas de analista un nivel por debajo | Lámina de atlas: relieve, anotación y tipografía editorial |
| Sirve sobre todo a | Analista (SUPUESTO) | Propietario o esquiador (SUPUESTO) | Lectura sosegada, impresión, escala de grises (SUPUESTO) |
| Naturaleza del dato | Sello + borde sólido/discontinuo/trama | Etiqueta + forma del contenedor + icono | Trama + forma + sello |
| Coste estimado (la propia ficha) | L (el mayor coste oculto: equivalente textual accesible del mapa) | ver ficha §12 | L, por fases |
| Riesgo principal que declara | Móvil: el peor caso de las tres | Que la pantalla de respuesta parezca un aviso oficial (R1); depende de arreglos de datos previos (PX-03, IA-08, PX-10) | Que la estética de atlas inspire más confianza de la que merece |

## Lo que he observado yo (no solo lo que dicen las fichas)

Abrí las tres maquetas en Chromium a 1280, 390 y 320 px (OBSERVADO):

- Las tres: **0 peticiones externas, 0 errores de JavaScript, 0 px de desbordamiento horizontal** y cartel «MAQUETA con datos SINTÉTICOS» visible.
- **A a 390 px:** el mapa queda recortado por la izquierda (el rótulo del aviso se lee «…ICIAL (ficticio)») y la fila de pestañas se corta sin mostrar sus etiquetas. El desbordamiento medido es 0 porque el contenido queda recortado, no porque quepa. Coincide con el riesgo que la propia ficha A declara; la maqueta no lo resuelve.
- **C a 390 px:** se apila en una columna legible; la leyenda de las 7 naturalezas y los estados (desconocido, dato viejo, error) se ven completos.
- **B:** pantalla de respuesta legible; el aviso oficial va en un bloque aparte del resto.

**No probado por nadie:** lector de pantalla real, dispositivo físico, `forced-colors`, escala de grises ni daltonismo, rendimiento en móvil, ni ninguna prueba con usuarios. Los contrastes que citan las fichas son cálculos de los agentes, no mediciones mías.

## Lo que ninguna dirección resuelve

- Los fallos de datos del plan consolidado (PX-03 aviso «vigente» fijado al emitir, IA-08 avisos sin filtrar por zona, PX-01, PX-10): sea cual sea la dirección, una pantalla que lo expone todo saldría llena de UNKNOWN hasta arreglarlos.
- La unificación de los tokens `--mp-*` con «Cresta y cota».
- «SEPI» no está definida en los documentos leídos por los agentes; las fichas la dejan como UNKNOWN.
- Portinatx: apenas esbozado en las maquetas.

## Revisión independiente (verificador `testing-reality-checker`, 17-12-2026)

Veredicto: **NEEDS WORK para las tres como material de decisión**; no elige ganadora. Sin P0 que impida enseñarlas como propuesta una vez anotados estos límites. Hallazgos (todos OBSERVADOS con Chromium salvo que se indique):

- **A:** a 390 px la fila de pestañas se cortaba y el mapa recortaba el aviso oficial. *Corregido en la maqueta* (`flex-shrink`, `meet`); sigue sin resolver: el texto del mapa queda a 7,6–9,7 px efectivos y el panel de capas queda comprimido. Otras: un dato observado a las 14:40 con «ahora» a las 14:00 (*corregido a 13:40*); el mensaje del hueco observado calcula mal la hora más cercana; la hora local se pierde y solo se anuncia UTC; las pestañas son botones con `aria-selected` sin `role="tab"`; el amarillo se usa para diagnóstico aunque la ficha lo reserva a aviso.
- **B:** atribuía un aviso ficticio a un organismo real (*corregido: «Organismo X»*). Siguen: la maqueta pinta 6 naturalezas, no 7 (falta «interpolado»); no hay línea de tiempo ni corte observado→pronóstico; el nivel «AMARILLO ●●» contradice su propia ficha (amarillo = ●); en escala de grises pronóstico y desconocido dependen del texto y el icono, no del trazo.
- **C:** el texto SVG del mapa llega a 4,2–5,8 px a 390/320 px, lo que contradice su regla «nada a menos de 12 px»; en el mapa solo algunas naturalezas llevan sello con texto; la línea de tiempo es una imagen estática sin teclado; el color «oficial» se usa también en el cartel y en el marcador «ahora»; la hora sintética dice CEST en una fecha de CET.
- **Contradicciones entre las tres:** el «interpolado», el nivel de aviso (tres codificaciones distintas para el mismo amarillo) y el nombre de la naturaleza de la «cota» difieren; conviene unificarlos antes de G2 sea cual sea la elegida.
- **No cubierto por nadie:** lector de pantalla real, escala de grises y daltonismo renderizados, `forced-colors`, impresión, dispositivo físico y cualquier prueba con usuarios. El riesgo de que una pantalla «parezca un aviso oficial» es SUPUESTO en las tres y no está medido.

## Recomendación del asistente para el criterio «esquiadores» (NO es la decisión)

El titular fijó el criterio (17-12-2026): la mejor para el público objetivo, esquiadores. Lo que sigue es una **propuesta razonada**, no un registro de decisión; el titular debe confirmarla o cambiarla. Todo lo que atribuye comportamiento a los esquiadores es **SUPUESTO**: no hay usuarios investigados.

**Propuesta: B «Hoy primero» como estructura, con dos préstamos.**
- **Por qué B (SUPUESTO + OBSERVADO):** un esquiador consulta en móvil, con prisa, a menudo con guantes, sol fuerte y mala cobertura, y quiere una respuesta antes que un mapa. B es la única que pone esa respuesta en primer lugar y se apila bien en columna. A es la peor en móvil (lo medí: pestañas y aviso recortados, texto del mapa de 7,6–9,7 px) y está pensada para un analista; C lee bien en móvil pero su estética de atlas pesa más como lectura sosegada que como consulta rápida.
- **Préstamo de C:** la codificación de la naturaleza por trama, forma y sello, porque tiene que sobrevivir al sol en pantalla (escala de grises y daltonismo). Hay que subir antes sus tamaños de texto (hoy 4–6 px en móvil).
- **Préstamo de A:** la línea de tiempo con el corte visible observado→pronóstico, que B no diseñó (hueco F-B3) y que un esquiador necesita para «¿cuándo mejora?» y «¿qué ventana tengo?».
- **Lo que B no resuelve para esquiar:** la ficha no baja a lo propio de la estación (nieve y cota en cada estación, viento en remontes, estado de pistas, fuente y hora de cada dato). Ese contenido existe en el producto (parte de esquí, cotas, Nieve) pero ninguna maqueta lo diseña. Tampoco hay datos de pistas y remontes oficiales en el motor: habría que mostrarlos como UNKNOWN, no inventarlos.
- **Riesgos que persisten:** que «Hoy» parezca un aviso oficial (R1, el más grave de B); y que, sin arreglar antes PX-03, IA-08 y PX-10, la pantalla salga llena de UNKNOWN. La ficha B propone no publicarla hasta entonces.
- **Prueba barata antes de fijar nada:** la de cinco segundos («¿oficial o propio?») y una de lectura en móvil al sol con unos pocos esquiadores reales. Sin ella, esto sigue siendo una hipótesis.

## Registro de decisión (del titular)

| Campo | Valor |
|---|---|
| Dirección elegida | **A · Mesa de trabajo** ([ficha](direccion-A-mesa-de-trabajo.md) · [maqueta](direccion-A-mesa-de-trabajo.html)) |
| Fecha | 2026-12-17 |
| Quién decide | El titular (decisión-dueño). Los agentes y el asistente solo propusieron y verificaron. |
| Motivos (palabras del titular) | «La más completa». Criterio previo indicado: la mejor para el público objetivo, esquiadores. |
| Condiciones o ajustes exigidos | **24-12-2026:** en el móvil se abre con la pantalla «Hoy» de la dirección B y el mapa queda a un toque; en el ordenador se mantiene la A. Propuesto por el asistente al enseñarle las tres maquetas y aceptado por el titular («ok»). |
| Pruebas previas que se piden | **No las ha fijado el titular.** Se recomiendan, sin ser condición: la de cinco segundos «¿oficial o propio?» y una lectura en móvil al sol con esquiadores reales. |

**Riesgos abiertos de la dirección elegida** (verificados, no decididos):
1. **Móvil:** la recomendación del asistente para el criterio «esquiadores» era B; la elección de A **va en sentido contrario** en lo que más importa a un esquiador en la montaña (consulta rápida en móvil). Medido en la maqueta: a 390 px el texto del mapa queda a 7,6–9,7 px efectivos y el panel de capas queda comprimido (las pestañas y el aviso ya se corrigieron). Los rótulos críticos deben ser HTML, no SVG.
2. **Coste:** L según su propia ficha; el mayor coste oculto es el equivalente textual accesible del mapa.
3. **Lectura de «aviso oficial»:** riesgo de que un mapa lleno de capas parezca oficial (contra 4 de la ficha A); sin medir con personas (SUPUESTO).
4. **Pendientes de la maqueta A:** mensaje del hueco observado mal calculado, hora local que se pierde (solo UTC), pestañas sin `role="tab"`, amarillo usado para diagnóstico aunque la ficha lo reserva a aviso.
5. **Unificación previa a G2:** el «interpolado», el nivel de aviso y el nombre de la naturaleza de la «cota» difieren entre las tres fichas; fijarlos en el contrato.
6. **Datos:** sea cual sea la dirección, PX-03, IA-08, PX-01 y PX-10 siguen sin arreglar y la pantalla saldría llena de UNKNOWN hasta entonces.
7. **Esquí:** A tampoco baja a la estación (nieve y cota por estación, viento en remontes, pistas); el motor no tiene datos oficiales de pistas y remontes y se mostrarían como UNKNOWN.

El prototipo de G2 (#144) está en [`lab/vnext/`](../../../../lab/vnext/README.md).
