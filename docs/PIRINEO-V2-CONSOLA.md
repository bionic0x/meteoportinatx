# Consola del Pirineo (`/pirineo/`, antes v2) · nieve, esquí y montaña

**Estado: EXPERIMENTAL. Es la consola principal del Pirineo desde el 16-12-2026**, por decisión del titular. Ese mismo
día, primero estuvo en paralelo en `/pirineo/v2/` y después pasó a ser la principal.

| Ruta | Archivo | Qué es |
|---|---|---|
| `/pirineo/` | `src/pirineo_app.html` | Esta consola |
| `/pirineo/clasica/` | `src/pirineo_clasica.html` | La consola anterior, conservada como referencia con un aviso que enlaza aquí |
| `/pirineo/v2/` | `src/pirineo_v2_app.html` | Redirección a `/pirineo/`, para no romper los enlaces compartidos |

Las pruebas de la consola anterior (idioma, avisos y móvil) siguen activas contra `pirineo_clasica.html`.

## 1. Qué es

Es la misma interfaz que la consola de Portinatx (`src/portinatx_app.html`), aplicada al Pirineo oriental:

- **Mismos elementos:** tokens de color y tipografía, cabecera, barra plana de pestañas, tres tarjetas de ejes en
  Vigilancia y rejillas «mapa + columna de gráficos».
- **Diferencias:**
  - no hay mar;
  - la pestaña **Nieve y esquí** ocupa el sitio de «Mar»;
  - el acento es el del dominio montaña (turquesa) y no el naranja de Portinatx, para que los dos observatorios no
    se confundan.

Archivo: `src/pirineo_app.html`. Reutiliza `pirineo_observatory.js`, `pirineo_atmos.js` y los datos del motor
(`core`, `dem`, `grid`, `series`, `extended`).

| Pestaña de Portinatx | Pirineo v2 |
|---|---|
| Vigilancia | Tres ejes. Mapa de relieve con capas, modelo y hora animable. Gráficos de nieve 72 h por estación, racha en cimas y collados y franja de avisos. Observación por altitud y resumen del parte de esquí |
| Satélite | Visores oficiales (no integrados) |
| Atmósfera | Perfil detallado, punto de control y tabla de 700 hPa |
| Territorio | Corte vertical, cotas a 72 h, accesos (puertos y carreteras) y puntos de control |
| **Mar → Nieve y esquí** | §2 |
| Superficie | Flujo y föhn, inversión, observación y avisos |
| Modelos | Contraste por punto y serie de 3 h |
| Ensemble | Metaanálisis a 15 días |
| Forense, Gobernanza, Laboratorio | Igual que en `/pirineo/`. Gobernanza añade la fila del parte de esquí |

## 2. Nieve y esquí: todo el territorio, no solo estaciones

Las secciones están ordenadas por lo que necesita quien va a esquiar mañana. Cada bloque dice de dónde sale:

1. **Parte de mañana y 10 días** (agente). Resumen, fecha de generación y antigüedad. Pasadas 30 h, el parte se
   marca «NO VIGENTE» pero sigue visible.
2. **Estaciones y sectores** (agente). Pistas, km, remontes, cotas, espesor, calidad y última nevada, forfait,
   enlaces esquiables y hora de cada fuente. Un `null` se muestra como «no publicado», nunca como 0 ni como «cerrado».
3. **Aludes** (agente, transcrito del boletín oficial, más los enlaces del motor). Un nivel ausente se pinta en gris,
   «sin nivel publicado», nunca con el color del nivel 1. El motor no estima la estabilidad del manto.
4. **Cimas, collados y travesías** (motor). Temperatura, nieve, racha, ventisca y fase en la altitud real de cada
   punto.
5. **Ventanas de frío para producir nieve** (motor). Usa el umbral SUPUESTO de Tw ≤ −2 °C de noche, con el bulbo
   húmedo aproximado como T − (T − Td)/3.
6. **Nieve en el territorio** (motor, `core.orografia.estaciones_esqui`). Las 17 áreas del Pirineo oriental, también
   las que no cubre el parte. Para cada una: cota de copo efectiva y parte del desnivel por encima de ella. Esto
   indica dónde caería como nieve, no si hay nieve en las pistas.
7. **Próximos 10 días** (agente). El metaanálisis propio sigue en Ensemble: son fuentes distintas y no se promedian.
8. **Veredicto por perfil, predicción de montaña de AEMET y fuentes del parte.**

## 3. Ejes de Vigilancia

1. **Aviso oficial** (AEMET CAP o MeteoAlarm): toma el nivel más alto entre los avisos vigentes o próximos. Si las
   fuentes no se pudieron comprobar, muestra UNKNOWN. Los niveles de aludes que transcribe el agente no entran en
   este eje: solo una remisión al boletín oficial (revisión independiente U4).
2. **Observado en montaña, ≤90 min:** estaciones frescas, T mínima, racha máxima e inversión. Si no hay ninguna
   estación por encima de 1800 m, lo dice.
3. **Diagnóstico propio, montaña:** cota de copo, nieve a 24 h, racha en crestas, ventisca, engelante y föhn.
   **Sin semáforo**: el borde es el turquesa del dominio y nunca el amarillo, el naranja ni el rojo de aviso, para que
   no pase por un aviso oficial (revisión UX R-01 y revisión independiente S2).

## 4. Datos del parte

- **Contrato:** `parte-esqui/1` (`src/pirineo_esqui.py`).
- **Instalación:** `python3 src/pirineo_esqui.py instalar parte.json`.
- **Servicio:** parte opcional `esqui` del dominio `pirineo` en `src/nowcast.py`; si falta, 404.
- **Publicación:** `scripts/build_site.py` lo publica solo si valida.
- **Agente:** `docs/agency/07-AGENTE-PARTE-ESQUI.md`.

## 5. Límites

- **Fuera del motor:**
  - el estado de pistas, remontes, enlaces y forfait (lo publican las estaciones);
  - la estabilidad del manto (la evalúa el boletín oficial);
  - el estado de las carreteras de Andorra y del departamento 66 (no tienen fuente abierta).
- **Áreas sin serie propia en el motor:** Ax 3 Domaines, Ascou-Pailhères, Mijanès-Donezan y Camurac. Quedan al
  norte del recuadro del motor (`BOX` de `src/pirineo.py`, hasta 42,68 N). Allí no hay DEM del motor, así que nieve y
  racha salen «sin punto», sin rellenarse con un punto vecino. Las opciones y la recomendación están en
  `docs/PROPUESTA-PIRINEO-DOMINIO-NORTE.md`, pendientes de decisión.
- **Puyvalador y Pal Arinsal** sí están en el recuadro. Tienen punto propio en `POIS` (`puyvalador_esqui`, `pal_arinsal`)
  con las coordenadas y la base de su área en la tabla de relieve:
  - **Puyvalador** (cerrada): 42,65 N 2,09 E, base 1700 m. El punto de snow-forecast (42,6525 N 2,0939 E) está a
    ~0,4 km. El id lleva sufijo porque `puyvalador` ya es el pueblo en la tabla.
  - **Pal Arinsal:** 42,572 N 1,4845 E, base 1550 m. Coincide con el núcleo de Arinsal de GeoNames.
  - **Altitud:** el DEM Terrarium del motor da ~1572 m y ~1483 m. La serie se pide a esa altitud, entre 70 y 130 m bajo
    la base publicada, y el desvío se publica en `pois[].desvio_m`.
  - **Vertiente:** la de su zona (Capcir = norte, Andorra = sur), igual que en la tabla. No entran en `CORTE`, que es el
    corte Andorra–Cerdanya.
  - **Relieve:** su ficha en `src/pirineo_orografia.json` es la del área `est_*`. Mismas coordenadas, misma muestra:
    Masella y `est_masella` ya eran idénticas. No hizo falta regenerar el DEM.
  - **Coste:** dos ubicaciones más en la única petición de puntos a Open-Meteo (34 → 36, +6 %, cada 6 h). En el respaldo
    MET Norway, dos peticiones más. Unos 9 kB más en `series.json` (~+6 %; estimado con series sintéticas, no medido
    en un ciclo real). Cambiar `POIS` invalida una vez la caché `dem.json`, que vuelve a bajar las teselas Terrarium. El
    sidecar ERA5-Land (`scripts/sidecar_era5land_pirineo.py`) pedirá también dos puntos más en su próxima ejecución;
    hasta entonces no hay climatología para ellos y no se emite nota de rareza.
  - **Efectos secundarios:** como cualquier punto de tipo `estacion`, entran como control en la exposición de carreteras.
    Pal Arinsal comparte punto y relieve con el pueblo `arinsal`. Puyvalador añade un control a ~2,5 km del pueblo, que
    puede cambiar la cota de copo asignada a muestras cercanas del Capcir. El ledger puede emparejarlos con una
    estación de Météo-France a ≤3 km y ≤150 m; con las estaciones de hoy no se espera pareja, pero no está medido.
- **Correspondencia de identificadores entre el parte y el motor:** explícita en `ORO_POI`. Una unión que falla se ve
  como «—» y no se rellena.
- **Inglés parcial**, igual que en `/pirineo/`.
- **Avisos de MeteoAlarm:** el feed los da en inglés. La v2 rotula los conocidos en español y conserva el original
  entre paréntesis: «Nieve · moderado (original: Moderate snow warning)». No cambia el nivel, el área ni la vigencia,
  y un evento que no reconoce queda tal cual.
- **Cabecera:** cuenta las fuentes sin datos («7 fuentes sin datos») en lugar de listar sus claves internas; el
  detalle está en Gobernanza.
- **Seguridad:** el parte es contenido externo. La consola lo vuelve a sanear aunque haya pasado el validador:
  - niveles de aludes enteros de 1 a 5, o null;
  - estados de enlace dentro de una lista cerrada;
  - URL solo `https://`;
  - todo el texto pasa por `esc()`.
- **Pruebas:**
  - en navegador: `tests/test_pirineo_v2_browser.py`, con datos sintéticos;
  - servidor y sitio: `tests/test_unified.py`;
  - contrato: `python3 src/pirineo_esqui.py selftest`.
