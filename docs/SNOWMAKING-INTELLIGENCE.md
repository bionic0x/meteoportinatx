# Snowmaking Intelligence: diseño (v0.1, laboratorio)

**Estado (30-11-2026):** diseño y primer panel en `lab/v07` (sección «Snowmaking Intelligence»). **Experimental y
sin calibrar.** No es una recomendación de producción ni sustituye la decisión del equipo de pistas.

## 1. Pregunta que responde

> ¿En qué noches, en qué estación, en qué sector y a qué cota habrá ventanas continuas de bulbo húmedo
> suficientemente frío para producir nieve, y con qué acuerdo entre familias de modelos?

## 2. Unidades de análisis

| Nivel | Definición | Estado |
|---|---|---|
| **Estación** | Las 6 del dominio oriental (Masella, La Molina, Font-Romeu, Les Angles, Formiguères y Porté-Puymorens). Grandvalira y Pas de la Casa, cuando haya puntos | Hecho (6) |
| **Cota** | 1600, 1900, 2200 y 2500 m. Hoy, temperatura bajada con gradiente fijo | Hecho, con el límite del gradiente fijo |
| **Sector** | Zona de producción con orientación y posición topográfica: fondo, ladera o collado | **Pendiente** de la cartografía de cada estación y del inventario de cañones (`INNIVACION-INVENTARIO.md`) |

## 3. Entradas

1. **Ventanas por ensemble** (`scripts/nwp_experimental_10d.py`): fracción de miembros con ≥ 4 h seguidas de
   Tw ≤ −2, −4 y −6 °C por noche (17–09 UTC), por familia (ECMWF, NCEP, CMC y UKMO) y en media uniforme.
2. **Campos de mesoescala** (`atmos_fields.py`, ASI-01): Tw, viento, racha e isocero a unos 4 km. Sirven de
   contexto espacial y de viento: el viento fuerte reduce el rendimiento y transporta la nieve producida.
3. **Pendiente:** Tw observada (XEMA, Météo-France y, con permiso, CYNP), riesgo de inversión y cubeta fría
   (GEO-01b), y la DWD Tw de ICON-EU-EPS (NWP-08) cuando esté validada.

## 4. Clases de ventana (umbrales genéricos, **sin calibrar**)

| Tw | Lectura |
|---|---|
| ≤ −2 °C | Producción marginal posible, según el equipo |
| ≤ −4 °C | Producción eficaz habitual |
| ≤ −6 °C | Producción muy eficiente |

Son referencias genéricas del sector, no umbrales de ninguna estación concreta. Cada estación tiene equipos y
umbrales propios (sección 6).

## 5. Límites conocidos

- **Gradiente fijo:** las ventanas por cota no ven las inversiones. En noches de cubeta fría, el fondo del valle
  puede estar más frío y la ladera media más templada de lo que dice el panel.
- **Resolución:** los ensembles globales (~25 km) dan el mismo valor a estaciones cercanas. En el panel del
  30-11, Masella y La Molina coinciden, y también Font-Romeu, Les Angles y Formiguères. **No** es un acierto:
  es la misma celda del modelo.
- **Sin humedad observada** no hay verificación de Tw. ICON-EU-EPS y AIGEFS no aportan Tw en Open-Meteo.

## 6. Siguiente paso

1. Inventario técnico por estación (`docs/INNIVACION-INVENTARIO.md`): cañones, sectores, umbrales de arranque
   y capacidad de agua. La mayor parte necesita a las propias estaciones.
2. GEO-05 (protocolo de producción de nieve): ventanas previstas frente a producción real declarada, con
   protocolo congelado antes de mirar los datos.
3. Puerta de publicación: la misma que la v0.7 (QA, accesibilidad, verificación independiente y decisión del
   titular).
