# Dirección C — «Lámina cartográfica: relieve, narración y trama»

**Puerta G1 de la épica #77 (issue #143).** Propuesta de dirección visual, no decisión: la elige el titular. Proyecto experimental: nada de lo que muestra esta dirección es un aviso oficial ni sustituye a AEMET, Protección Civil, Meteocat, SMA o Météo-France.
**Maqueta:** [`direccion-C-lamina-cartografica.html`](direccion-C-lamina-cartografica.html) (estática, un solo archivo, datos sintéticos etiquetados).
**Perfiles aplicados:** `design-visual-storyteller` (narración y gráfico), `design-brand-guardian` (coherencia y reglas de marca) y `gis-cartography-designer` (relieve, simbolización y leyenda). Es un trabajo de diseño sobre papel: no hay pruebas con usuarios; todo lo de comprensión es **SUPUESTO**.

Etiquetas: **OBSERVADO** = comprobado en el repositorio o por cálculo; **SUPUESTO** = inferencia sin probar con personas; **UNKNOWN** = no se sabe.

---

## 1. Principio

> **La página es una lámina de atlas que se lee como un mapa anotado: el relieve es el papel, la narración son las anotaciones y la naturaleza del dato se dice con trama, forma y sello, nunca con el color solo.**

Cuatro reglas que lo sostienen:

1. **Color = magnitud o tema físico; trama/forma/sello = naturaleza.** El color responde «¿cuánto?» (lluvia, viento, temperatura); la trama responde «¿qué clase de afirmación es?». Así el mismo diseño sobrevive a escala de grises, daltonismo e impresión (contrato §2: «la naturaleza se distingue por algo más que el color»).
2. **El papel manda.** Fondo de papel cálido, tinta oscura, bordes de 1 px con contraste ≥ 3:1. La versión clara es la de referencia (impresa o al sol); hay variante nocturna con los mismos símbolos.
3. **El relieve nunca afirma nieve.** La rampa hipsométrica termina en roca cálida; **el blanco queda reservado a la nieve modelizada**, y siempre con trama de puntos y borde azul hielo (cierra GFX-01).
4. **Un solo lenguaje gráfico.** Mapa, corte vertical, cotas a 72 h y hodógrafa usan las mismas 7 tramas, las mismas formas de marcador y los mismos tipos de línea.

## 2. A quién sirve

| Persona (SUPUESTO, sin datos de usuarios) | Qué gana | Qué pierde |
|---|---|---|
| Esquiador o montañero que prepara el día | Ve «dónde está la nieve y el viento en el collado» sobre el terreno, con narración corta | Densidad: menos datos por pantalla que un panel |
| Residente que decide (propietario, ganadero) | Estados inequívocos: oficial vs. propio, y «desconocido» sin ambigüedad | Tendrá que aprender 7 tramas (mitigado: sello con texto siempre) |
| Analista / forense | Leyenda y procedencia imprimibles, citables en un informe | Los gráficos densos exigen más trabajo de diseño |
| Persona con baja visión, daltonismo o lector de pantalla | El significado no depende del tono; el texto del sello siempre está | Las tramas finas se degradan con zoom bajo o pantallas de baja densidad (ver §13) |

## 3. Sistema de trama, forma y sello (las 7 naturalezas)

Fuente de las naturalezas: `CONTRATO-ESTADO-VISUAL.md` §2. **Cada naturaleza tiene tres códigos independientes**; basta con ver uno para identificarla, y el sello textual lo confirma.

| Naturaleza | Trama (relleno) | Forma (marcador) | Línea (gráficos) | Sello (texto, siempre visible) | Dónde se pone |
|---|---|---|---|---|---|
| `aviso_oficial` | Sólido tinta con **marco doble** | Escudo (pentágono) | Doble trazo paralelo | «AVISO OFICIAL · organismo · zona · nivel · vigencia» | Bloque aparte; nunca dentro del mapa propio |
| `observado` | **Sólido** liso | Círculo lleno | Continua gruesa | «OBSERVADO hh:mm · hace N min · fuente» | Estaciones, radar, rayos |
| `pronostico` | **Rayas diagonales** (45°) | Círculo hueco | Discontinua larga | «PRONÓSTICO · modelo · ejecución · válido hh:mm» | Campos de modelo, series |
| `interpolado` | **Puntos finos** (granulado) sobre rayas | Rombo | Punteada | «INTERPOLADO (solo render) · modelo · ejecución» | Fotogramas intermedios |
| `diagnostico` | **Cuadrícula** (rejilla cruzada) | Triángulo | Trazo-punto | «DIAGNÓSTICO EXPERIMENTAL» | Cota efectiva, cubeta fría, föhn, advección |
| `escenario` | **Ondas** (líneas onduladas) + marca de agua «ESQUEMA» | Cuadrado de esquinas cortadas | Zigzag | «ESCENARIO ESQUEMÁTICO, NO ES PREVISIÓN» (sin hora real) | GEO-07, fixtures |
| `desconocido` | **Aspas «×» grises sobre papel, sin color de variable** y borde discontinuo | Cuadrado con «?» | **Hueco**: la línea se interrumpe | «DESCONOCIDO (UNKNOWN) · último dato hh:mm o sin dato» | Dato ausente o caducado |

Reglas de aplicación:

- **Combinación.** El color de la variable (p. ej. azul lluvia) se pinta *con* la trama de la naturaleza: un campo de lluvia pronosticada es azul con rayas; lluvia observada, azul liso. Dos naturalezas no comparten trama en ninguna capa.
- **UNKNOWN no es cero ni calma.** Un dato ausente no usa la rampa de la variable ni el color de «sin fenómeno»: lleva aspas grises, borde discontinuo y el rótulo. Un dato caducado conserva su valor en gris tachado más el rótulo «viejo (hace N h)»: sigue visible como incertidumbre, no desaparece.
- **Interpolado nunca entre observado y pronóstico** (contrato §3.4): la trama de puntos solo existe sobre rayas.
- **Sello obligatorio con texto.** Tamaño mínimo 12 px (en impresión, 8 pt); en móvil, el sello se abrevia («PRON.», «OBS.») pero la leyenda de la hoja da el nombre completo. El nombre accesible incluye la naturaleza (CE-12).
- **Tramas como patrones SVG reutilizables** (`<pattern>`), con densidad que aumenta al reducir zoom para no volverse «gris»; en capas de imagen (radar), el sello va en el marco, no sobre los píxeles.
- **Cierre de GFX-01.** Rampa hipsométrica: verde grisáceo → ocre → roca `#b9ae9c`/`#d6cdbd`; nada de blanco. Nieve modelizada: `#eaf6ff` con puntos y borde `#3F7FA6`. Cima: marfil con contorno oscuro.

**Lo que esta tabla NO garantiza (SUPUESTO):** que siete tramas se distingan de un vistazo a tamaño pequeño. Hay que medirlo con un test de reconocimiento (§14) antes de fijarlas.

## 4. Tipografía

| Rol | Familia | Razón |
|---|---|---|
| Títulos, topónimos, anotaciones | Serif de atlas (pila del sistema: Iowan Old Style / Palatino / Georgia), cursiva para accidentes naturales | Voz de lámina; nombres propios legibles; sin descargas |
| Datos, ejes, cifras, sellos | Sans del sistema (`system-ui`) en versalitas con espaciado para sellos; cifras tabulares | Neutra y compacta; no compite con el relieve |
| Valores técnicos (hPa, cotas) | Mono del sistema | Alinea columnas |

- **Sin fuentes remotas ni de terceros** (**SUPUESTO** a validar: si se quiere la identidad actual Saira Condensed / Public Sans / IBM Plex Mono, hay que alojarlas localmente y revisar licencia; la maqueta usa solo pilas del sistema).
- Escala: 12 / 14 / 16 / 20 / 28 px; texto de lectura ≥ 16 px en móvil; nada de datos a menos de 12 px.
- Términos técnicos con su explicación en lenguaje llano («cota de nieve: altitud a partir de la cual cae nieve»). Sin estados en inglés en la interfaz ES; «UNKNOWN» solo aparece entre paréntesis tras «Desconocido».

## 5. Paleta y contrastes

Contrastes calculados con la fórmula WCAG 2.x sobre el papel `#F4EFE3` (**OBSERVADO**, cálculo propio).

| Rol | Token | Hex | Contraste sobre papel | Uso |
|---|---|---|---|---|
| Papel | `--papel` / `--papel-2` | `#F4EFE3` / `#E9E2D0` | — | Fondo / paneles |
| Tinta | `--tinta` | `#1E2428` | 13,7:1 | Texto, trazos fuertes |
| Tinta apagada | `--tinta-2` | `#4B535A` | 6,8:1 | Texto secundario |
| Línea | `--linea` | `#7A7464` | 4,1:1 | Bordes de control (≥ 3:1) |
| Acento (marca Pirineo) | `--acento` | `#1F6B66` | 5,5:1 | Cabeceras, foco, enlaces |
| Aviso oficial | `--oficial` | `#8A2F1B` | 7,3:1 | **Solo** el bloque de aviso oficial (color reservado) |
| Curvas de nivel | `--curva` | `#8C5A2B` | 5,1:1 | Solo altitud |
| Lluvia | `--lluvia` | `#2C5AA0` | 6,0:1 | Rampa de un solo tono (claro → profundo) |
| Viento | `--viento` | `#5A3E9B` | 7,1:1 | Rampa índigo → magenta |
| Nieve (borde) | `--nieve-borde` | `#3F7FA6` | 3,8:1 (borde gráfico, ≥ 3:1) | Con relleno `#EAF6FF` y puntos |
| Desconocido | `--unk` | `#5E5E5E` | 5,7:1 | Aspas y rótulo; nunca un color de variable |

- **Rojo/naranja del aviso oficial es una excepción de color reservada**: el nivel se dice además con texto («Amarillo/Naranja/Rojo»), número de nivel y forma (escudo con 1, 2 o 3 barras). Amarillo y naranja eran casi indistinguibles en deuteranopía (ΔE 11,5, informe 04); aquí se distinguen por barras y texto, no por tono.
- **Variante nocturna** (`--papel #161C1F`, tinta `#E9E4D6`, 13,6:1): mismos símbolos; las tramas invierten el trazo. **SUPUESTO**: faltaría medir cada token en oscuro.
- **Impresión:** diseñada en blanco y negro primero; el color es refuerzo. Las tramas conservan su valor al fotocopiar en gris.
- Cada color tiene una sola semántica (cierra la crítica «un color, varios significados»).

## 6. Arquitectura de información

Un **espacio de trabajo** con el mapa como eje, encajado en el contrato de estado visual (§1: territorio, foco, corte, hora, modelo, nivel, capas):

```
┌ Cabecera: marca · territorio (Portinatx | Pirineo) · idioma ES/EN · estado de generación ┐
│ Cartel permanente: «Experimental — no es un aviso oficial»                              │
├──────────────┬───────────────────────────────────────────────┬───────────────────────┤
│ Capas +      │  LÁMINA (mapa con relieve y anotaciones)      │ Inspector de punto    │
│ leyenda de   │  · corte A–B dibujable                        │ y de corte            │
│ 7 naturalezas│                                               │ (misma lámina, en     │
├──────────────┴───────────────────────────────────────────────┴ pequeño)             ┤
│ Línea de tiempo: tramo observado | CORTE «ahora» | tramo pronóstico; huecos visibles │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

- **Vistas como pestañas de una sola lámina** (no páginas distintas), todas leen `EstadoVisual`: Ahora, Previsión, Atmósfera, Terreno, Nieve, Forense, SEPI.
- **Narración en tres niveles** (divulgación progresiva): (1) **titular de lámina** de una frase («Cota de nieve prevista en 1 850 m hacia las 18:00 — pronóstico»), (2) **anotaciones sobre el mapa** (máx. 5 llamadas numeradas), (3) **leyenda y procedencia** al pie, imprimibles.
- **Avisos oficiales en un único bloque** con marco doble (resuelve la duplicación IA-03), con organismo, zona, nivel y vigencia; el diagnóstico propio nunca se pinta dentro.
- El eje de tiempo siempre dice **hora local + zona** y la naturaleza del tramo (CE-12).

## 7. Las 7 vistas

| Vista | Qué muestra la lámina | Naturalezas dominantes | Gráfico firma |
|---|---|---|---|
| **Ahora** | Observaciones y avisos oficiales sobre el relieve; titular de situación | oficial, observado, UNKNOWN | Mapa de estaciones con anillo de edad |
| **Previsión** | Campos de modelo a la hora válida; línea de tiempo con corte observado/pronóstico | pronóstico, interpolado | Mapa con rayas y selector de ejecución |
| **Atmósfera** | Perfil vertical T/Td/Tw por nivel de presión, hodógrafa, índices | pronóstico, diagnóstico, UNKNOWN | Hodógrafa con la misma gramática de línea |
| **Terreno** | Relieve sombreado, curvas de nivel, corte A–B, exageración vertical solo visual (cotas reales) | observado (cotas reales), escenario | Corte vertical rotulado |
| **Nieve** | Cota de nieve y banda de incertidumbre 200–400 m como degradado; nieve modelizada con puntos | pronóstico, diagnóstico | Cotas 72 h con eje de hora legible |
| **Forense** | Reconstrucción de un episodio pasado con procedencia por capa; no modifica avisos oficiales | observado, diagnóstico, escenario | Línea de tiempo anotada |
| **SEPI** | **UNKNOWN: no hay definición en los documentos que he leído; se muestra como vista con la misma lámina y sus estados vacío/viejo/error hasta que el titular la defina.** | UNKNOWN | — (pendiente) |

Con Forense y escenarios GEO-07 la lámina lleva marca de agua y sello de escenario; **sin hora real** cuando es esquemático.

## 8. Estados

| Estado | Tratamiento en la lámina |
|---|---|
| **Vacío / sin dato** | Aspas grises sobre el relieve (que sigue visible como base) + rótulo «Desconocido (UNKNOWN): sin dato de [capa] a esta hora. Más cercano: hh:mm (a N min)». Nunca cielo despejado ni cero (CE-02, CE-09) |
| **Viejo / caducado** | Valor conservado en gris con tachado fino + sello «VIEJO: hace N h»; el anillo de edad de la estación se vacía; sigue visible como incertidumbre |
| **Error de carga** | Lámina con marco discontinuo, mensaje en llano («No se pudo cargar los datos. El mapa base se muestra sin datos meteorológicos») y botón **Reintentar**; nunca «esperando datos…» eterno (UI-03). Con datos de una generación anterior: se muestran con sello «VIEJO», no se mezclan generaciones (CE-10) |
| **Hueco en reproducción** | Hueco en la línea de tiempo y fotograma con aspas; no se interpola (CE-03) |
| **Movimiento reducido** | Sin reproducción ni transiciones; cambios instantáneos (CE-06) |

## 9. Móvil: 390 px y 320 px

- **390 px:** una columna. Orden: cartel experimental → titular → lámina (alto ≈ 60 vh) → barra de línea de tiempo → pestañas de vista como lista desplazable con **7 elementos y 44 px de alto** → leyenda plegable (por defecto muestra las 7 naturalezas en rejilla de 2 columnas, no oculta). Inspector como hoja inferior.
- **320 px:** leyenda en 1 columna; el sello se abrevia pero conserva icono de forma + sigla; el titular baja a 18 px; sin desplazamiento horizontal (reflujo, probado en la maqueta con `min-width: 0` y rejillas fluidas). Texto con espaciado ampliado (WCAG 1.4.12) sin recortes.
- El corte vertical se muestra a ancho completo con **máx. 5 etiquetas** (el solape de etiquetas era UI-05/GFX-08); el resto pasa a lista numerada bajo el gráfico.
- **No medido:** rendimiento en dispositivo real, WebGL en gama baja (**UNKNOWN**).

## 10. Accesibilidad

- **WCAG 2.2 AA como objetivo** (no certificado). Texto ≥ 4,5:1; bordes y símbolos gráficos ≥ 3:1 (OBSERVADO por cálculo en §5).
- **Información no solo por color:** trama + forma + texto (WCAG 1.4.1). Verificable en escala de grises y con simulador de deuteranopía/protanopía/tritanopía (**pendiente de ejecutar**).
- **Alternativa textual de cada lámina:** `role="img"` con nombre y descripción, y **tabla de datos** equivalente (lista de puntos con su naturaleza, valor y hora). El lienzo del mapa no es la única vía.
- **Teclado:** foco visible de 3 px; selección de puntos con flechas; línea de tiempo ← → y espacio (contrato §4).
- Objetivos táctiles ≥ 44 px; `prefers-reduced-motion` y `forced-colors` respetados (en alto contraste forzado las tramas siguen siendo trazos, no dependen del color). **Sin probar con lector de pantalla real.**
- Idioma: `lang` correcto por contenido; textos ES y EN al 100 % (la maqueta incluye alternador).

## 11. Pros

1. La **naturaleza del dato sobrevive a escala de grises, daltonismo e impresión** por construcción, no por parche.
2. Un solo lenguaje para mapa, corte, cotas y hodógrafa: menos «cuatro sistemas visuales».
3. El relieve como papel deja de afirmar nieve (GFX-01) y da a la nieve una identidad (puntos + borde).
4. La procedencia (sello) es **citable e imprimible**: útil para informes y para la vista Forense.
5. Identidad distintiva y sin dependencias de terceros (pilas del sistema, SVG propio).
6. UNKNOWN tiene una imagen propia y reconocible, difícil de confundir con calma.

## 12. Contras

1. **Carga de aprendizaje:** siete tramas más tres códigos por naturaleza son mucho vocabulario; sin el texto del sello, la gente no las recordará (**SUPUESTO**).
2. **Ruido visual:** tramas sobre un relieve sombreado compiten; con capas apiladas puede volverse sucio (moiré, «gris» al reducir).
3. **Rendimiento:** patrones SVG y relieve sombreado en móvil de gama baja pueden pesar; no medido.
4. **Tema claro por defecto** choca con el modo oscuro actual de la consola y exige rediseñar todos los gráficos existentes.
5. **Migración de identidad:** cambia tipografía y paleta de las cinco superficies; hay que reconciliar con los tokens `--mp-*` y «Cresta y cota» (plan consolidado, matiz a).

## 13. Riesgos honestos

- **La estética editorial seduce más de lo que informa.** Una lámina bonita transmite autoridad; el usuario puede **confiar de más** en un diagnóstico experimental solo por parecer un atlas. Mitigación: sello de naturaleza obligatorio, cartel permanente «experimental», y prueba de que un lector no iniciado distingue oficial de propio (prueba de 5 segundos, **por hacer**).
- **El sello puede convertirse en decoración** que nadie lee. Mitigación: el sello cambia de contenido con el dato (hora, edad, ejecución), no es un adorno fijo.
- **El relieve sombreado puede dar falsa precisión** (parece terreno medido y no la malla del modelo). Mitigación: celdas del modelo visibles y nota de resolución en capas de pronóstico (GFX-02).
- **Las tramas finas se pierden** con compresión, zoom bajo o pantallas de baja densidad; el texto es la red de seguridad, pero la señal visual rápida se degrada.
- **Impresión:** no se ha probado en una impresora real; el comportamiento en gris es esperado, no medido.
- **Coste de mantenimiento:** una gramática de 7 códigos exige disciplina en cada capa nueva; sin una prueba automática, se erosiona.

## 14. Coste

| Bloque | Coste | Nota |
|---|---|---|
| Tokens, pilas tipográficas, 7 patrones SVG y componente «sello» | **S–M** | Base común |
| Leyenda, estados vacío/viejo/error, cartel, tarjeta de aviso oficial | **M** | |
| Relieve sombreado + curvas + anotaciones en el mapa 2D | **M–L** | Depende de la fuente del MDE (**UNKNOWN**) |
| Rediseño de corte, cotas 72 h, hodógrafa con gramática común | **L** | El mayor bloque |
| Variante nocturna e impresión | **M** | |
| **Total de la dirección** | **L** | Faseable: tokens y estados primero |

Pruebas que habría que hacer antes de fijar la dirección: reconocimiento de las 7 tramas a 24 px; simulación de daltonismo y escala de grises sobre las capturas de `docs/ux-review/img/`; test de 5 segundos «¿oficial o propio?»; medición de rendimiento en móvil.

## 15. Qué NO resuelve

- **No cambia los datos ni el motor:** el vigente de los avisos (PX-03), el filtrado por zona (IA-08), la nieve 24 h en UNKNOWN (PX-01) y la inversión vacía son de backend/lógica.
- **No elige el modelo de interacción** del mapa (gestos, búsqueda); solo el aspecto.
- **No decide qué es SEPI** ni qué contiene (**UNKNOWN** en los documentos leídos).
- **No resuelve la unificación de tokens** `--mp-*` frente a «Cresta y cota»; la asume pendiente.
- **No sustituye** pruebas con usuarios, lector de pantalla real, alto contraste forzado ni dispositivos físicos.
- **No es una previsión ni un aviso**: la maqueta usa datos sintéticos y no debe usarse para decidir nada.

## 16. Supuestos y no cubierto

- SUPUESTO: reconocibilidad de las tramas, comprensión de los sellos y percepción de autoridad; ningún dato de usuarios reales.
- SUPUESTO: disponibilidad local y licencia de cualquier tipografía distinta de las del sistema.
- SUPUESTO: contrastes de la variante nocturna fuera de la tinta principal.
- UNKNOWN: definición de la vista SEPI; fuente y resolución del MDE; rendimiento móvil.
- No cubierto: `forced-colors`, lector de pantalla, impresión real, simulador de daltonismo ejecutado, la vista Forense con datos reales.
