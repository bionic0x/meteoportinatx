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

1. **Previsión de estación a 24 h** calculada automáticamente por modelo, separada del estado de las pistas. **Parte de mañana y 10 días** (agente). Resumen, fecha de generación y antigüedad. Pasadas 30 h, el parte se
   marca «NO VIGENTE» pero sigue visible.
2. **Estaciones y sectores** (agente). Pistas, km, remontes, cotas, espesor, calidad y última nevada, forfait,
   enlaces esquiables y hora de cada fuente. Un `null` se muestra como «no publicado», nunca como 0 ni como «cerrado».
3. **Aludes** (agente, transcrito del boletín oficial, más los enlaces del motor). Un nivel ausente se pinta en gris,
   «sin nivel publicado», nunca con el color del nivel 1. El motor no estima la estabilidad del manto.
4. **Cimas, collados y travesías** (motor). Temperatura, nieve, racha, ventisca y fase en la altitud real de cada
   punto.
5. **Ventanas de frío para producir nieve** (motor). Usa el umbral SUPUESTO de Tw ≤ −2 °C de noche, con el bulbo
   húmedo aproximado como T − (T − Td)/3.
6. **Nieve en el territorio** (motor, `core.orografia.estaciones_esqui`). Las 23 áreas del Pirineo oriental y central, también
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
- **Extensión norte.** Ax 3 Domaines, Ascou-Pailhères, Mijanès-Donezan y Camurac tienen serie propia
  hasta 42,80 N. La malla de rutas llega hasta 42,80 N si se completa el bloque norte. Ver [integración y límites](PIRINEO-V2-INTEGRACION.md).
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
- **Extensión oeste (16/12/2026).** `BOX` pasa de 1,40° E a 0,45° E (queda 42,28–42,80 N × 0,45–2,22 E). Las 23 áreas
  de «Nieve en el territorio» tienen punto propio en `POIS` y salen con nieve y racha de su serie; ninguna queda «sin
  punto».
  - **Áreas nuevas:** Baqueira Beret, Cerler, Boí Taüll, Espot, Port Ainé y Tavascan.
    - Punto: infonieve.es, con contraste en snow-forecast o tiempo.com a ≤1,2 km. Base y techo: cotas inferior y
      superior de snow-forecast. En el DEM Terrarium la base sale a ±45 m en todos.
    - Se descartaron dos puntos de snow-forecast que no caían en la estación: Boí Taüll en un valle a 1108 m y
      Baqueira a 1870 m.
    - Zonas y vertiente: Aran, vertiente norte (atlántica); Ribagorza, Alta Ribagorça y Pallars Sobirà, vertiente sur.
  - **Relieve en un dominio aparte (17/12/2026).** Las seis áreas tienen ficha de relieve completa, calculada con el
    mismo método y los mismos parámetros que la tabla oriental en un dominio occidental
    (`scripts/build_orografia_oeste.py`). Los valores orientales no cambian. Método, controles y un hallazgo sobre el
    borde oeste de la tabla oriental: [PIRINEO-RELIEVE-OESTE.md](PIRINEO-RELIEVE-OESTE.md). En «Nieve en el territorio»
    salen con cota efectiva y parte del desnivel sobre la cota, calculadas con el perfil propio de su zona.
  - **Perfil vertical propio** (`PERFIL_ZONA`, `PROFILE_POINTS`): `aran` (42,72 N 0,85 E) y `pallars` (42,52 N
    0,95 E). Son puntos representativos elegidos (SUPUESTO). El de la Cerdanya queda a 70–130 km y el del Ariège, a
    ~70 km de Aran: no se usan para el oeste. Sin su perfil, la cota del punto es UNKNOWN. La tabla de puntos de la
    consola principal y de la clásica usa ese perfil (`puntos[].perfil_zona`), y también lo usan el observatorio y las
    tarjetas, que leen `puntos[].cotas`.
  - **Avisos:** se añade la zona de AEMET «Valle de Arán» (692501; Baqueira) en MeteoAlarm y en el CAP de AEMET. Cerler
    ya estaba en «Pirineo oscense», y Pallars y Alta Ribagorça en «Pirineo de Lleida».
  - **Coste:**
    - puntos a Open-Meteo: de 40 a 46 ubicaciones (+15 %, cada 6 h), más dos perfiles;
    - respaldo MET Norway y sidecar ERA5-Land: seis peticiones más cada uno;
    - DEM de `app.json`: el doble de celdas (malla ~131 × 444; ~150 kB frente a ~74 kB, estimado por celdas; con
      42,83 N se midieron 159 kB);
    - `series.json`: ~+15 %.
  - **Observaciones de Clima y Nieve Pirineos** (17/12/2026): 11 estaciones de Aran y Ribagorza, con las coordenadas
    del operador. Salen en la tabla de observaciones. No entran en la inversión observada, que es la del Pirineo
    oriental. Detalle: `docs/OBS-NET.md` §2.
  - **Malla del mapa y de rutas** (17/12/2026): llega al oeste (0,45–2,20° E; 396 celdas) como bloque opcional. Si
    falla, la malla oriental se publica intacta, con la nota «oeste» en `grid.json`, y en el oeste las capas de
    temperatura, precipitación y racha quedan en gris: es un dato ausente, no calma. Coste, cuota y fallos:
    `docs/RUTAS-PIRINEO.md`. No cambian `CORTE` ni `FOEHN_PAIRS`.
  - **El mapa** (17/12/2026): tiene tres encuadres. «Oriental» (por defecto) va de 1,40 a 2,22° E; «Central», de Cerler
    a Andorra (0,45–1,50° E); y «Todo» es el DEM entero. Cada encuadre conserva la proporción geográfica (km de ancho
    por km de alto), así que el relieve ya no se deforma. Un punto fuera del encuadre no se dibuja ni se rotula, y el
    rótulo pasa a la izquierda del punto cuando no cabe a la derecha. La consola recuerda el encuadre elegido. La
    capa «cota» sigue pintando con el perfil sur (Cerdanya). Fuera del encuadre oriental, la leyenda lo advierte: en
    cada punto vale la cota de la tabla de puntos, con el perfil de su zona. La consola clásica
    (`src/pirineo_clasica.html`) no tiene encuadres.
  - **Dominios de SEPI** (`src/pirineo_dominios.py`): no cambian. Aran y Benasque siguen «preparados» y el Pallars no
    tiene dominio. Ese registro gobierna la verificación científica con estaciones de observación. Activarlo exige
    permiso de la fuente y una estación del operador (`can_activate`), y los resultados de SEPI no se extienden al oeste
    (`sepi_applicable`). Los puntos de previsión del oeste son diagnóstico de modelo, sin la verificación local del
    dominio oriental.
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
