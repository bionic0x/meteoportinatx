# OBS-NET-02 · Ampliación preparada de Clima y Nieve Pirineos

**Fecha:** 30-11-2026. **Estado:** el permiso está vigente desde el #104 (uso citando la fuente). Se consultan las
4 estaciones de Andorra, igual que antes. El resto queda **preparado, no activo**. No cambia ningún cálculo
predictivo.

## 1. Comprobación de la publicación (30-11-2026, ciclo de las 11:51 UTC)

En `pirineo/api/core.json` publicado (OBSERVADO):
- Estado de la fuente: `cnp: ok · 4 estaciones`.
- **Atribución presente**, con el texto del permiso y la web de la red.
- **Se muestran 3 estaciones:** Port d'Envalira (2.408 m, 3,4 °C), Bordes d'Envalira (1.935 m, 7,2 °C) y El Tarter
  (1.720 m, 4,8 °C), con 0–4 minutos de antigüedad.
- **Incles no aparece:** su último dato es del 21-11 y el motor descarta toda observación de más de 24 h.

El estado de la fuente decía «4 estaciones» y la página mostraba 3. **Corregido aquí:** el estado de cada red de
observación dice cuántas estaciones leídas se ocultan por antigüedad. Es solo un texto; no cambia ningún cálculo.

## 2. Registro de estaciones (`CNP_REGISTRY` en `src/pirineo.py`)

| Prioridad | Estaciones | Estado |
|---|---|---|
| P0, Andorra y eje de Envalira (dominio actual) | Port d'Envalira, Bordes d'Envalira, El Tarter, Incles | **Activas** |
| P1, esquí y transectos altitudinales | **Aran:** Salardú (1.275) → Baqueira (1.625) → Pla de Beret (1.845). **Benasque:** Castejón de Sos (905) → Benasque (1.130) → Cerler (1.530) → Llanos del Hospital (1.758). **Tena y Aragón:** Sallent (1.285) → Portalet (1.795), Canfranc Estación (1.190) → Candanchú (1.555) | **Preparadas**, sin consultar |

Las demás estaciones del inventario (Pirineo occidental, Prepirineo y fuera del Pirineo) no se registran.

**Una estación P1 solo se activa con dos condiciones:**
1. **Coordenadas y metadatos del operador.** Ni las tablas ni las fichas publican coordenadas (comprobado en la de
   Envalira). No se inventan.
2. **Decisión del titular de ampliar el dominio publicado.** Hoy el dominio es Cerdanya, Capcir y Andorra; todas
   las P1 están en el Pirineo central.

## 3. Límites de la red para nuestro uso (OBSERVADO en la tabla de Envalira)

- Las tablas publican T (actual, máxima y mínima con hora), precipitación e intensidad máxima del día, y
  **no publican humedad**. **Sin HR no hay bulbo húmedo observado desde CYNP**, así que no puede verificar las
  ventanas de innivación por sí sola.
- La vía para conseguir HR y series completas es WeatherLink compartido por el operador, o una exportación suya
  (`OBS-NET.md` §4). Hay que pedirlo.

## 4. Condiciones de uso aplicadas

| Condición | Implementación |
|---|---|
| Cadencia | Como mínimo, la del permiso (30 min), aplicada como TTL de la caché. Con 4 estaciones son 8 peticiones por hora; con las 15 del registro serían 30 |
| Atribución | El texto del permiso se añade a `atribuciones` siempre que se usan sus datos |
| Caché | `_cached(..., max_age_min=180)`: si falla una consulta, se sirve el último dato con su edad |
| Revocación | Sin permiso vigente no hay consulta **ni** se usa la caché anterior (`pirineo.py`, bucle de fuentes) |
| Clase en la verificación | B con `qc=UNKNOWN` hasta el protocolo de control de calidad Davis (`OBS-QC-DAVIS.md`) |

## 5. Evidencia de la autorización

El repositorio solo guarda la **referencia** (`permisos/cnp.json`). La prueba de la autorización (el mensaje de la
red) tiene que guardarla el titular en almacenamiento **privado**: el archivo privado de DATA-PERSIST cuando esté
activo (Google Drive o el repositorio privado), nunca en este repositorio.
