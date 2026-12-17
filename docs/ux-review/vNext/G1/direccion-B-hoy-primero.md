# G1 · Dirección B «Hoy primero»: pantalla de respuesta por territorio

**Estado:** propuesta de diseño para la puerta G1 de la épica #77 (issue #143). No es implementación ni decisión: la decide el titular.
**Método:** `design-ux-researcher` (hipótesis explícitas, sin inventar datos), `design-persona-walkthrough` (recorridos cualitativos) y `design-ui-designer` (jerarquía, sistema, estados).
**Marcas:** **OBSERVADO** = visto en el repositorio o en los informes 00, 01 y 04. **SUPUESTO** = hipótesis sin validar con usuarios. **UNKNOWN** = no sabemos.
**Aviso:** proyecto experimental. Esta pantalla no es un aviso oficial y no sustituye a AEMET, Protección Civil, Meteocat, SMA ni Météo-France. No contiene órdenes de evacuación ni de navegación.
**Maqueta:** [`direccion-B-hoy-primero.html`](direccion-B-hoy-primero.html), estática, con datos **sintéticos** etiquetados.

## 1. Principio

> **Primero la respuesta honesta, después la herramienta.** La primera vista de un territorio dice, en cuatro bloques cortos y siempre en el mismo orden: **qué dicen los avisos oficiales, qué se observa, qué estima el modelo y qué se desconoce.** El mapa y las vistas de analista existen, pero un nivel por debajo.

Razón (OBSERVADO): hoy la consola del Pirineo aterriza en Vigilancia, un panel de metadatos con UNKNOWN, y «no hay respuesta a ¿qué va a pasar en mi sitio?» (01, §3; plan consolidado, «Por qué es un lío», punto 2; hallazgo IA-02). Decidir (`/decidir/`) ya intenta esa respuesta, pero queda aparte, no enlaza con Rutas y esconde los números a ~2,2 pantallas (04, Persona A).

Tres reglas de la pantalla:
1. **Orden fijo por autoridad de la fuente:** oficial, observado, estimado, desconocido. El orden no cambia según el tiempo que haga.
2. **Lo oficial se muestra literal y separado.** Lo propio nunca se redacta como si fuera aviso.
3. **Lo que falta ocupa sitio.** Un dato ausente o viejo tiene su propia fila rotulada; nunca desaparece ni se pinta como calma ni como 0.

## 2. A quién sirve (hipótesis, no investigación)

Las personas vienen de 04 y de DECISION-P0; **todo comportamiento descrito es SUPUESTO** (`docs/EVALUACION-USUARIOS-P1.md` declara sesiones no realizadas, OBSERVADO).

| Persona | Pregunta de entrada (SUPUESTO) | Qué necesita en la primera pantalla | Riesgo si falla |
|---|---|---|---|
| Propietario de segunda residencia en la Cerdanya | «¿Qué hay para mi zona y debo mirar algo?» | Avisos de su zona, lluvia/nieve/viento previstos por un modelo, qué falta | Lee calma donde hay ausencia de datos |
| Esquiador de estación (Masella, Grandvalira, Font-Romeu, Les Angles) | «¿Cómo está mañana arriba?» | Cota de nieve, racha y nieve estimadas con modelo y hora; aviso oficial | Toma una estimación por boletín |
| Esquiador de travesía (Jordi en 04) | «¿Es viable mi ruta a mi hora?» | Lo oficial primero, un enlace claro a Ruta | Pierde 3 saltos buscando Rutas (OBSERVADO en 04) |
| Analista / curioso | «¿Cómo se ha calculado?» | Un paso a Atmósfera, Terreno, Nieve, Forense, SEPI | Se siente recortado; mitigación: acceso siempre visible |

Fuera de alcance: personas con responsabilidad operativa (protección civil, gestores de pistas); esta pantalla no es para decidir por ellas.

## 3. Arquitectura de información

Tres niveles. **Nivel 1** es lo que se ve al entrar. **Nivel 2** se abre desde un bloque (un toque). **Nivel 3** es la consola de analista.

```
Territorio (selector: Pirineo · Portinatx)         <- EstadoVisual.territorio
└─ N1  HOY  (pantalla de respuesta, 1 columna)
     ├─ Cabecera: territorio, punto, hora local + zona, edad del ciclo, cartel experimental
     ├─ 1 Avisos oficiales      (naturaleza aviso_oficial)
     ├─ 2 Lo observado          (observado)
     ├─ 3 Lo que estima el modelo  (pronostico + diagnostico, separados)
     ├─ 4 Lo que se desconoce   (desconocido)
     └─ Leyenda de naturalezas + pie de honestidad
├─ N2  Detalle de un bloque, Mapa, Ruta
└─ N3  Analista: Atmósfera · Terreno · Nieve · Forense · SEPI · Gobernanza/Laboratorio
```

**Contrato con `EstadoVisual`** (CONTRATO-ESTADO-VISUAL §1): Hoy lee `territorio`, `foco`, `tiempo.valido_utc`, `modelo`, `generacion` e `idioma`; al pasar a Mapa o Analista se conserva el foco y la hora (CE-01). Hoy muestra **una sola generación** e indica cuál (CE-10). Usa la taxonomía §2 tal cual, sin añadir naturalezas.

**Reducción de duplicación (IA-03, OBSERVADO como problema):** los avisos viven en un único componente «Avisos oficiales»; Mapa y Analista lo reutilizan, no lo reescriben. Igual para puntos y modelo.

## 4. Las 7 vistas

| # | Vista | Nivel | Contenido | Naturalezas | Salidas |
|---|---|---|---|---|---|
| 1 | **Hoy** | 1 | Los cuatro bloques, para el punto elegido; titular honesto de una frase | las cuatro + leyenda | a 2–7 |
| 2 | **Avisos oficiales** (detalle) | 2 | Texto literal por organismo, zona, nivel, inicio y fin, hora de emisión, enlace al original; filtrado por zona (IA-08) | `aviso_oficial` | Hoy |
| 3 | **Observado** (detalle) | 2 | Estaciones, radar, rayos con hora y antigüedad de cada una; huecos visibles | `observado` | Hoy, Mapa |
| 4 | **Estimación del modelo** (detalle) | 2 | Pronóstico por modelo y ejecución; diagnósticos propios en sección aparte; discrepancia entre modelos | `pronostico`, `diagnostico` | Hoy, Analista |
| 5 | **Qué falta** | 2 | Lista de fuentes ausentes o caducadas, desde cuándo y qué impide valorar | `desconocido` | Hoy |
| 6 | **Mapa** | 2 | Territorio 2D con la misma selección; relieve 3D como modo | las del contrato por capa | Hoy, Analista |
| 7 | **Analista** | 3 | Atmósfera, Terreno, Nieve, Forense, SEPI (más Ruta y Gobernanza) | todas, con su etiqueta | Hoy |

Nota: «Ruta» (GPX local) se enlaza desde Hoy y no guarda GPX en el estado (CONTRATO §1).

## 5. Anatomía de la pantalla «Hoy»

1. **Cabecera** (siempre visible, no se colapsa): territorio, punto, «válido a las HH:MM (CET)», «ciclo emitido hace N min», y el sello **EXPERIMENTAL · no es un aviso oficial**.
2. **Titular honesto**, generado por reglas, nunca con «todo en calma». Ejemplos de forma: «Hay 1 aviso oficial vigente para tu zona. Hay 2 fuentes sin dato.» o, sin avisos pero con ausencias: «No consta ningún aviso oficial en la lectura. Eso no significa calma: faltan 3 fuentes.»
3. **Bloque 1 · Avisos oficiales.** Una tarjeta por aviso: organismo, zona, fenómeno, nivel (texto y forma), vigencia, emitido. Si la fuente oficial no se ha podido leer: **UNKNOWN**, nunca «sin avisos».
4. **Bloque 2 · Lo observado.** Tres a cinco magnitudes clave con valor, unidad, estación o fuente y antigüedad. Lo caducado va atenuado y con «hace 4 h», no se oculta.
5. **Bloque 3 · Lo que estima el modelo.** Magnitudes con modelo y ejecución; los diagnósticos propios (cota efectiva, cubeta fría, föhn) en un sub-bloque con etiqueta «diagnóstico experimental».
6. **Bloque 4 · Lo que se desconoce.** Fuentes ausentes o viejas y el efecto: «sin estación en el par: no se puede valorar föhn».
7. **Siguiente paso**: «Ver el mapa», «Planificar una ruta», «Ver el detalle de analista». Son enlaces, no instrucciones de actuación.
8. **Pie**: leyenda de naturalezas y la nota de que no sustituye a los organismos, **arriba y no al final** (corrige PX-04/PX-09).

## 6. Codificación de naturalezas sin depender del color

Cada naturaleza se distingue por **cuatro canales redundantes**; el color es el quinto y opcional. Cumple el requisito del contrato: legible en escala de grises y con lector de pantalla.

| Naturaleza | Etiqueta textual (ES / EN) | Forma del contenedor | Borde / trama | Icono (forma, no color) | Lector de pantalla |
|---|---|---|---|---|---|
| `aviso_oficial` | AVISO OFICIAL / OFFICIAL WARNING | Rectángulo con muesca de sello | Borde continuo grueso | Escudo | «Aviso oficial de [organismo]…» |
| `observado` | OBSERVADO / OBSERVED | Rectángulo | Borde continuo fino | Punto lleno | «Observado a las…» |
| `pronostico` | PRONÓSTICO / FORECAST | Rectángulo | Borde de guiones largos | Reloj | «Pronóstico del modelo X, ejecución…» |
| `diagnostico` | DIAGNÓSTICO EXPERIMENTAL / EXPERIMENTAL DIAGNOSIS | Rectángulo, esquina cortada | Borde punteado + trama diagonal tenue | Matraz | «Diagnóstico experimental propio…» |
| `escenario` | ESCENARIO ESQUEMÁTICO, NO ES PREVISIÓN / SCHEMATIC SCENARIO, NOT A FORECAST | Rectángulo | Borde doble + trama de puntos | Boceto | «Escenario esquemático, no es previsión» |
| `interpolado` | INTERPOLADO / INTERPOLATED | Valor con subrayado ondulado | — | Dos puntos y línea | «Valor interpolado para el render» |
| `desconocido` | DESCONOCIDO (UNKNOWN) | Rectángulo | Borde discontinuo + trama de cruces | Interrogación | «Desconocido. No es calma ni cero» |

Reglas:
- La **etiqueta textual va siempre dentro de la tarjeta**, al principio, en mayúsculas pequeñas; no solo en la leyenda.
- UNKNOWN **no usa nunca un valor numérico ni cero**; el espacio del valor se llena con «—» más el texto «desconocido».
- Un dato caducado conserva su naturaleza y añade «hace N h» y trama de «antiguo»; no pasa a gris «apagado» indistinguible de UNKNOWN. UNKNOWN y «antiguo» se separan por el texto, no por la intensidad.
- Colores: una paleta de acompañamiento, validada en escala de grises y con simulación de deuteranopía **antes** de adoptarla (pendiente, no medido aquí). Amarillo y naranja de nivel de aviso se distinguen por el **texto de nivel y el número de marcas** (●, ●●, ●●●), no por el tono (PX/A11Y: casi no se distinguen en deuteranopía, OBSERVADO en el plan).

## 7. Estados: vacío, viejo y error

| Estado | Qué se ve | Qué NO se hace |
|---|---|---|
| **Cargando** | Esqueleto con los cuatro bloques y «Cargando…»; fin con el tiempo límite | «Esperando datos…» eterno (UI-03) |
| **Vacío legítimo** (fuente leída, sin avisos) | «La fuente oficial se leyó a las HH:MM y no consta ningún aviso para [zona].» | Titular de calma; icono verde de «todo bien» |
| **Fuente no disponible** | Bloque con naturaleza `desconocido`: «No se pudo leer [fuente] desde HH:MM» | Mostrar «sin avisos» o 0 |
| **Dato viejo** | Valor visible con «hace N h», trama de antiguo y su umbral; sube un aviso en el titular | Ocultarlo o repintarlo como actual; mezclar con generación nueva |
| **Todo UNKNOWN (F2)** | Titular: «No hay datos suficientes para responder» y la lista de qué falta (CE-09) | Pintar calma en cualquier bloque |
| **Generaciones mezcladas (F7)** | Una sola generación, indicada (CE-10) | Empalmarlas |
| **Error de carga** | Mensaje en ES/EN, causa si se conoce, botón «Reintentar», último ciclo bueno marcado como viejo | Pantalla en blanco; reintento silencioso infinito |
| **Hora sin dato en una capa** | «Sin dato a esta hora; el más próximo es de HH:MM (a N min)» (CE-02) | Saltar en silencio |
| **Aviso caducado** | Se retira de «vigentes» al calcular la vigencia **en el momento de mostrar**, no al emitir (PX-03) | Mostrar caducado como vigente |

## 8. Móvil: 390 px y 320 px

Diseño **móvil primero**, una columna. (OBSERVADO como problema previo: la consola se dibuja a 980 px sin viewport; el viewport ya se corrigió en parte, ver 05. Esta propuesta lo presupone.)

- **390 px:** cabecera compacta (2 líneas) + titular + los 4 bloques apilados; cada tarjeta muestra 3 líneas y «Ver detalle». Barra de acceso inferior de 3 destinos: **Hoy · Mapa · Analista** (≥ 44 × 44 px, UI-06). Meta: el titular y el bloque 1 completos **sin desplazar** (a medir, SUPUESTO).
- **320 px:** sin barra inferior horizontal con 3 elementos si no cabe: pasa a menú «Más». Sin tablas anchas: pares «etiqueta / valor» apilados. Texto sin truncar con puntos suspensivos en etiquetas de naturaleza. Reflujo hasta zoom 200 % sin desplazamiento horizontal (WCAG 1.4.10).
- Las 12 pestañas planas **desaparecen del nivel 1** (corrige UI-02, 5 de 12 desbordaban a 390 px). En Analista, las pestañas se agrupan en un selector.
- Sin dependencia de hover. Gestos alternativos con botón para cualquier acción de mapa.
- Tarjetas con `min-width: 0` y `overflow-wrap: anywhere` para nombres largos de estación.

## 9. Accesibilidad

- `lang` estático en el HTML y `lang` en fragmentos en otro idioma; doctype y viewport (A11Y-01).
- Orden de lectura = orden visual = orden de autoridad. Cada bloque es una `section` con `aria-labelledby`; el titular honesto es un `h1`/`h2` coherente y el resumen no se anuncia como alerta (no `role="alert"`), salvo un error de carga.
- Cada tarjeta lleva la naturaleza en **texto** y en el nombre accesible. La leyenda es una lista, no una imagen.
- Contraste de texto ≥ 4,5:1 y de bordes y controles ≥ 3:1 (los bordes a 1,35:1 de UI-09 son un defecto a corregir).
- Foco visible; objetivos ≥ 44 px; todo con teclado; selector de territorio y punto con etiqueta.
- `prefers-reduced-motion`: sin animaciones ni reproducción automática (CE-06).
- Alto contraste forzado: los bordes y tramas usan `currentColor` y `forced-colors` conserva las diferencias de forma.
- Lenguaje claro: términos técnicos con su explicación («cota de nieve: altitud a partir de la cual cae nieve»); sin «NOT_INTEGRATED» ni estados en inglés en la interfaz ES; EN completo con la misma estructura.
- **No probado:** lector de pantalla real, dispositivo físico, zoom del SO, alto contraste forzado (igual que 04). Esta ficha y la maqueta no sustituyen esa prueba.

## 10. Pros

1. Responde a la queja central («es un lío», IA-02, P0) con una sola pantalla y una estructura estable.
2. Reutiliza `/decidir/` y los datos existentes de `core.json`; el nivel 1 es sobre todo composición.
3. Pone el aviso oficial **primero y separado**, lo que mejora la seguridad de lectura (PX-04, PX-09).
4. Hace visible la ausencia: UNKNOWN es ciudadano de primera, lo que protege del error más grave.
5. Reduce la duplicación de avisos y puntos (IA-03) y las 12 pestañas planas.
6. Compatible con el contrato `EstadoVisual`: no inventa estado propio.

## 11. Contras y riesgos (honestos)

| ID | Riesgo | Sev. | Mitigación | Estado |
|---|---|---|---|---|
| R1 | **Una pantalla de respuesta parece un aviso oficial.** Un titular, tarjetas con nivel y un orden de «aviso primero» imitan el formato de un parte oficial; el usuario puede atribuir al producto la autoridad de AEMET o Meteocat. | **P0** | Naturaleza dentro de cada tarjeta, sello «EXPERIMENTAL» en la cabecera y no al pie; **el producto no emite niveles propios con los colores y nombres oficiales** (verde/amarillo/naranja/rojo); el diagnóstico propio con escala y vocabulario distintos; los avisos oficiales como cita literal con enlace al original; revisión con `support-legal-compliance-checker` y prueba de comprensión. | SUPUESTO: riesgo real, **no medido** |
| R2 | El **titular de una frase** resume y, al resumir, puede dar falsa calma («sin avisos») o falsa alarma. | P0 | Titular por reglas determinadas y revisables; prohibido «sin riesgo», «todo en calma»; siempre menciona lo que falta. | SUPUESTO |
| R3 | **Falsa precisión:** mostrar un valor del modelo grande en el primer vistazo se lee como medición (GFX-02). | P1 | Modelo y ejecución junto al valor, rango entre modelos, forma de pronóstico. | OBSERVADO en la versión actual |
| R4 | El analista siente que la herramienta se ha «escondido». | P2 | Acceso a Analista siempre visible; sin pérdida de funciones. | SUPUESTO |
| R5 | **Fatiga de UNKNOWN:** si hay muchas ausencias, el bloque 4 se vuelve ruido y se ignora (hoy «Nieve 24 h: UNKNOWN» en 9 puntos, PX-01). | P1 | Agrupar por causa, priorizar las que impiden valorar; arreglar la ingesta es prerrequisito (fuera de esta ficha). | OBSERVADO el origen |
| R6 | **La pantalla depende de datos que hoy fallan:** vigencia de avisos fijada al emitir (PX-03), avisos sin filtrar por zona (IA-08), «Datos antiguos» por umbral de 60 min (PX-10). Maquillarlos con un buen diseño sería peor. | **P0** | Esos arreglos son **condición previa** de publicar Hoy; hasta entonces, Hoy no sale. | OBSERVADO |
| R7 | Hay que decidir qué «punto» responde un territorio entero (Font-Romeu no es la Cerdanya). | P1 | Selector de punto obligatorio y visible; sin «media del territorio». | SUPUESTO |
| R8 | Una pantalla única por territorio no cubre Portinatx (marina, torrente) con la misma forma. | P2 | Misma estructura de 4 bloques con contenido propio; validar aparte. | SUPUESTO |
| R9 | El resto del equipo (C, D, E, F) trabaja ya contra el contrato; B añade un nivel que ellos no diseñaron. | P2 | Hoy solo consume estado; no pide campos nuevos. | OBSERVADO que no pide campos |

## 12. Coste

| Pieza | Coste | Nota |
|---|---|---|
| Componente de tarjeta con naturaleza (texto, borde, icono, SR) | **S** | Base del sistema; se reutiliza |
| Bloque Avisos oficiales (zona, vigencia en tiempo de lectura) | **M** | Incluye el arreglo de PX-03 e IA-08 |
| Bloques Observado y Modelo con edad/ejecución | **M** | Datos ya en `core.json` (SUPUESTO: suficiente; a comprobar) |
| Titular honesto por reglas | **M** | Reglas + revisión + pruebas de CE-09 |
| Estados vacío/viejo/error | **M** | Plantilla común |
| Bilingüe ES/EN | **S–M** | Cadenas y revisión |
| Reorganizar navegación (3 destinos + Analista) | **L** | Toca la consola de 12 pestañas |
| Prueba con usuarios y lector de pantalla | **M** | Imprescindible; hoy inexistente |
| **Total** | **L** | Orden de magnitud, no estimación en horas |

## 13. Qué NO resuelve

- **No arregla los datos** (PX-01, PX-03, PX-10, PX-12, IA-08): los expone; sin arreglarlos, Hoy dirá mucho UNKNOWN.
- **No resuelve el sistema visual** (cuatro estilos, 25 tamaños de fuente, UI-04): solo define el contenedor de naturalezas.
- **No decide el mapa 2D/3D ni el movimiento** (equipos C, D y E).
- **No valida comprensión:** no hay datos de usuarios; el riesgo R1 sigue **sin medir**.
- **No certifica seguridad**: no avisa de aludes, carreteras ni pistas, no da órdenes de evacuación ni navegación.
- **No da cobertura** de zonas sin fuente oficial integrada (p. ej. «Satélite/radar: NOT_INTEGRATED»).
- **No es un diseño visual final**: la maqueta usa datos sintéticos y una paleta provisional sin validar en daltonismo.

## 14. Qué se puede decidir en G1 y qué no

Decidir: si el nivel 1 es una pantalla de respuesta (sí/no), el orden de bloques, y la política de titular (R1, R2).
No se puede decidir con lo que hay: si entienden la diferencia oficial/propio (UNKNOWN; requiere sesión con usuarios) ni cuánto se desplaza el móvil (SUPUESTO, a medir en la implementación).

**Prueba mínima propuesta antes de implementar (SUPUESTO de método, no resultados):** prueba de cinco segundos con la maqueta, pregunta única «¿Esto es un aviso oficial? ¿Qué falta?», con personas del perfil A, B y C; el éxito se define antes de hacerla.
