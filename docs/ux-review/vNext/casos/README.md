# Casos visuales 2D/3D sintéticos para el contrato de estado visual

Material para que los equipos C (2D), D (3D), E (movimiento) y G (QA) trabajen **contra los mismos casos** desde
el primer día, sin datos reales ni previsiones. Contrato: [`../CONTRATO-ESTADO-VISUAL.md`](../CONTRATO-ESTADO-VISUAL.md).

| Archivo | Contenido |
|---|---|
| `estado-visual.schema.json` | JSON Schema (2020-12) de `EstadoVisual` v0.1. Rechaza claves no previstas (por ejemplo, un GPX), naturalezas fuera de la taxonomía, horas que no estén en UTC y exageraciones fuera de 1–5× |
| `casos.json` | Estado base (Font-Romeu, AROME, 700 hPa), catálogo de capas con su naturaleza y su eje temporal (con un hueco de radar declarado) y los 12 casos CE-01 a CE-12, cada uno con su acción y el resultado esperado |

**Origen de los datos:**
- **Reales, tomados de la generación publicada del 28-11-2026:**
  - coordenadas y cota de los puntos (`core.pois`);
  - identificador del modelo;
  - paso de 3 h de `grid`;
  - cadencia de 10 min del radar.
- **Inventado:** todo lo demás. Cualquier pantalla que use estos casos debe decir «Datos de ejemplo».

**Pruebas:** `tests/test_casos_visuales.py` (en el CI) valida cada estado contra el esquema con un validador mínimo
en Python puro. Comprueba además:
- que hay exactamente un caso por criterio;
- que la hora más próxima de CE-02 se calcula y no se salta;
- que el hueco de radar no está en el eje;
- que los estados observados, desconocidos o de escenario no llevan modelo;
- que los fixtures de UI-00 citados existen.

**Qué falta, y es trabajo de los equipos tras G1:**
- capas de datos de ejemplo con forma real (rejillas y perfiles), para que las vistas tengan algo que pintar;
- el almacén de estado y su serialización (equipo F);
- la ejecución de CE-01 a CE-12 en navegador (equipo G).
