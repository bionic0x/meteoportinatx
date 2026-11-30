# v0.7: rediseño desde cero (laboratorio)

**Estado (30-11-2026):** primer prototipo funcional en `lab/v07/index.html`, **sin publicar**. `lab/` no entra en
la compilación de Pages. No sustituye a la v0.6 ni cambia el motor.

## 1. Principios

1. **Bilingüe completo** (español e inglés) en textos, unidades, fechas y etiquetas accesibles. Sin estados
   crudos ni códigos internos en la interfaz.
2. **Tres ejes siempre separados:** aviso oficial, observación y diagnóstico del modelo. Un dato ausente se
   muestra como «sin dato» (trazo discontinuo), nunca como 0.
3. **Lectura física antes que iconos:** mapa, corte vertical y comparación entre modelos. El usuario ve dónde,
   a qué cota y con qué acuerdo entre fuentes.
4. **Ligero y sin dependencias externas** en el núcleo. El 3D y la animación se cargan bajo demanda, como el
   relieve de GEO-06.
5. **Accesible:** WCAG 2.2 AA; foco visible; `prefers-reduced-motion` y `prefers-color-scheme`; gráficos con
   `aria-label` y tablas con encabezados.

## 2. Vistas priorizadas

| Prioridad | Vista | Estado en el prototipo | Datos |
|---|---|---|---|
| 1 | **Mapa 2D** de puntos, coloreado por la variable y el modelo elegidos, con el trazado del corte | Hecho (SVG) | `pirineo/api/core.json`: `pois`, `puntos`, `box`, `corte` |
| 2 | **Corte vertical** Andorra → Cerdanya: relieve DEM por punto y valor del modelo, sin interpolar entre puntos | Hecho (SVG) | `corte`, `pois.alt_dem`, `puntos` |
| 3 | **Comparación multimodelo** por lugar (AROME HD, ICON-EU, IFS): T, Td, Tw, racha, precipitación y nieve | Hecho (tabla) | `puntos[].modelos` |
| 4 | **15 días por familia**: fracción de miembros con nieve ≥ 5 cm | Hecho (líneas, con huecos si falta el dato) | `pirineo/api/extended.json`: `family_daily` |
| 5 | **Atmósfera 3D** (isocero, Tw = 0 y nubosidad en volumen sobre el relieve) | Pendiente | Necesita campos en rejilla por niveles. `grid.json` publicado hoy tiene 120 bytes y está vacío (OBSERVADO) |
| 6 | **Animación de frentes** (θe a 850 hPa, presión) | Pendiente | Necesita campos sinópticos horarios; hoy no los hay. Sin campos no se dibuja ningún frente |

Capturas del prototipo, con datos reales del ciclo de las 14:34 del 30-11:
`docs/datos/v07/lab-escritorio-20261130.png` y `docs/datos/v07/lab-movil-20261130.png`.

## 2b. Atmospheric Spatial Intelligence (1-12-2026, laboratorio)

| Vista | Estado | Datos |
|---|---|---|
| Relieve, superficie y viento (mesoescala ~4 km): Tw, T, nieve, racha e isocero, con sombreado y flechas | Hecho (canvas) | `lab/v07/datos/campos.json` (ASI-01) |
| Frentes: θe a 850 hPa, zona frontal diagnóstica, viento a 850 hPa, celdas bajo el terreno y animación | Hecho | Ídem (rejilla sinóptica) |
| Corte vertical con perfiles del modelo (1000–500 hPa) e isoterma de 0 °C | Hecho | Ídem (perfiles) |
| Atmósfera 3D isométrica (relieve, Tw e isocero), con giro y exageración vertical | Hecho (sin WebGL) | Ídem |
| Snowmaking Potential (antes «Intelligence»): estación × cota × noche, con desglose por familia; ventanas meteorológicas, no producción | Hecho | `lab/v07/datos/ventanas.json` (`docs/SNOWMAKING-INTELLIGENCE.md`) |

La animación se desactiva con «reducir movimiento». Un dato ausente se muestra con trama, nunca como 0.

## 3. Hallazgos del prototipo (para el equipo de diseño)

Con los campos reales del 30-11 (ICON-EU, `docs/datos/v07/asi-campos-reales-20261130.png`):
- **P1:** la zona frontal sale en celdas aisladas (3–9 por hora con la v0.2, frente a 19–33 en la v0.1). Hace
  falta suavizar θe antes del gradiente (como en Hewson, 1998) y exigir continuidad. Sin eso, la «línea» de
  frente no se lee.
- **P1:** el campo de superficie a ~4 km sale ruidoso porque la cota de cada nodo es la del punto exacto, no la
  media de la celda. El sombreado del relieve exagera el ruido. Conviene la base de GEO-06 para el relieve.
- **P2:** la vista 3D con exageración 2× es legible; por encima de 4× el relieve parece puntiagudo.

- **P1:** en móvil, el texto de los SVG es demasiado pequeño (ejes de 9–10 px escalados). Hace falta tipografía
  en unidades de pantalla o etiquetas HTML superpuestas.
- **P1:** la paleta de 6 pasos no se ha validado para daltonismo ni con el contraste del tema claro. La etiqueta
  «DWD» en el tema claro tiene poco contraste.
- **P2:** el mapa no tiene relieve de fondo ni etiquetas de lugar. Hay que decidir entre teselas propias (sin
  terceros de pago) y la base de GEO-06.
- **P2:** el selector de estación de 15 días muestra el identificador interno (`masella`), no el nombre.

## 4. Puertas antes de publicar (no se publica sin pasarlas todas)

1. Revisión de UX y arquitectura de información con tareas reales (`design-ux-researcher`, `design-ux-architect`).
2. Auditoría de accesibilidad WCAG 2.2 AA (`testing-accessibility-auditor`).
3. Rendimiento en un dispositivo real: LCP ≤ 2,5 s en móvil con datos reales (GEO-06b).
4. Acabado visual (`design-ui-finish-gate-reviewer`) y verificación independiente (`testing-reality-checker`).
5. **Decisión del titular.**

## 5. Uso

Sirve la carpeta `lab/v07/` con cualquier servidor estático. Por defecto lee los JSON publicados en GitHub Pages;
con `?datos=<url>/` lee otra API (por ejemplo, una compilación local).
