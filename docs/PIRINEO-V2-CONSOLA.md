# Consola Pirineo v2 (`/pirineo/v2/`) · nieve, esquí y montaña

**Estado: EXPERIMENTAL, en paralelo.** La consola actual (`/pirineo/`) no cambia. La v2 la sustituirá solo cuando la
apruebe el titular (decisión del 16-12-2026: «en paralelo primero»).

## 1. Qué es

Es la misma interfaz que la consola de Portinatx (`src/portinatx_app.html`), aplicada al Pirineo oriental:

- **Mismos elementos:** tokens de color y tipografía, cabecera, barra plana de pestañas, tres tarjetas de ejes en
  Vigilancia y rejillas «mapa + columna de gráficos».
- **Diferencias:**
  - no hay mar;
  - la pestaña **Nieve y esquí** ocupa el sitio de «Mar»;
  - el acento es el del dominio montaña (turquesa) y no el naranja de Portinatx, para que los dos observatorios no
    se confundan.

Archivo: `src/pirineo_v2_app.html`. Reutiliza `pirineo_observatory.js`, `pirineo_atmos.js` y los datos del motor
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
- **Cobertura del motor (ampliada el 16/12/2026).** `BOX` pasa de 42,28–42,68 N × 1,40–2,22 E a 42,28–42,83 N ×
  0,45–2,22 E. Las 23 áreas de la tabla tienen punto propio en `POIS` y salen con nieve y racha de su serie; ninguna
  queda «sin punto».
  - **Ariège y Donezan** (`ax3d`, `ascou_esqui`, `mijanes_esqui`, `camurac_esqui`), y antes **Puyvalador**
    (`puyvalador_esqui`) y **Pal Arinsal** (`pal_arinsal`). Se usan el punto y la base de su área `est_*` en la tabla de
    relieve. Su ficha de relieve es la misma muestra, con las mismas coordenadas: Masella y `est_masella` ya eran
    idénticas. Los ids llevan sufijo porque `ax`, `ascou`, `mijanes`, `camurac` y `puyvalador` ya son pueblos en la
    tabla. Contraste: infonieve.es o snow-forecast publican el punto a ≤1,6 km. En el DEM Terrarium la base sale a
    ±35 m, salvo Puyvalador (−128 m) y Pal Arinsal (−67 m).
  - **Oeste:** Baqueira Beret, Cerler, Boí Taüll, Espot, Port Ainé y Tavascan.
    - Punto: infonieve.es, con contraste en snow-forecast o tiempo.com a ≤1,2 km. Base y techo: cotas inferior y
      superior de snow-forecast. En el DEM Terrarium la base sale a ±45 m en todos.
    - Se descartaron dos puntos de snow-forecast que no caían en la estación: Boí Taüll en un valle a 1108 m y
      Baqueira a 1870 m.
    - Zonas y vertiente: Aran, vertiente norte (atlántica); Ribagorza, Alta Ribagorça y Pallars Sobirà, vertiente sur.
  - **Sin ficha de relieve en el oeste** (`POIS_SIN_RELIEVE`). Baqueira, Cerler, Boí Taüll y Espot quedan al oeste del
    dominio de `src/pirineo_orografia.json` (1,15° E). Port Ainé y Tavascan están dentro, pero a unos 5 km del borde,
    donde el modelo lineal no ve el relieve a barlovento. En «Nieve en el territorio» salen con cota efectiva y fracción
    UNKNOWN («sin ficha de relieve»); no se inventa una cota. El generador (`scripts/build_orografia_pirineo.py`) se
    los salta para no extrapolar en silencio. Para darles ficha hay que ampliar el dominio de la tabla hacia el oeste y
    regenerarla con su DEM. Es un cambio aparte, porque cambia todos los valores calibrados.
  - **Perfil vertical propio en el oeste** (`PERFIL_ZONA`, `PROFILE_POINTS`): `aran` (42,72 N 0,85 E) y `pallars`
    (42,52 N 0,95 E). Son puntos representativos elegidos (SUPUESTO). El de la Cerdanya queda a 70–130 km y el del
    Ariège, a ~70 km de Aran: no se usan para el oeste. Sin su perfil, la cota del punto es UNKNOWN. La tabla de
    puntos de las dos consolas usa ese perfil (`puntos[].perfil_zona`).
  - **Avisos:** se añade la zona de AEMET «Valle de Arán» (692501; Baqueira) en MeteoAlarm y en el CAP de AEMET. Cerler
    ya estaba en «Pirineo oscense», y Pallars y Alta Ribagorça en «Pirineo de Lleida».
  - **Coste:** de 36 a 46 ubicaciones en la petición de puntos a Open-Meteo (+28 %, cada 6 h) y dos perfiles más. El
    respaldo MET Norway y el sidecar ERA5-Land, diez peticiones más cada uno. El DEM de `app.json` pasa de ~55 kB a
    159 kB (malla 138 × 444; 66 teselas Terrarium, ~12 s una vez al cambiar `POIS`). `series.json` crece ~+28 %
    (estimado por número de puntos).
  - **Sin cambios:** la malla del mapa (`src_grid_om`, 0,05° en el Pirineo oriental). Fuera de ella las capas de
    temperatura, precipitación y racha del mapa quedan en gris: es un dato ausente, no calma. Tampoco cambian `CORTE`
    ni `FOEHN_PAIRS`.
  - **El mapa:** abarca de Cerler al Capcir. El Pirineo oriental ocupa ahora un tercio del ancho y sus rótulos se
    solapan más. La capa «cota» del mapa sigue pintando con el perfil sur (Cerdanya), así que en el oeste es
    orientativa; en cada punto vale la cota de la tabla de puntos.
  - **Météo-France:** la verificación diaria (departamentos 66 y 09) recorta por `BOX` y ahora incluye estaciones del
    Ariège hasta 42,83 N. El ledger puede emparejarlas con los puntos nuevos.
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
