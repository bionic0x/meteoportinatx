# ALP · paired regional vertical replay

19 December 2026. Independent local replay of frozen ALP pilot artifact
17232229862 (run 50309732112), SHA-256
151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f.
Preserve this and the Grandvalira native pilot artifact 17238805970 in
private Drive under regional-profiles using existing main-only opt-in,
exact hashes, size and independent readback. Persistence must be verified
after merge; no new model requests.

ICON-EU and AROME standard, same requested 18 Dec 09Z cycle (unattested).
Four sites, 67 common future hourly labels per site, after the later
acquisition time, 20 bands from 1600–2550m. Existing column/interpolate
contract, MAX_GAP 1500m and psychrometric Tw. Different returned grids
and model topography; no claims of same air column or observations.

| Site | Both | Only AROME | Only ICON | Neither | Disagree Tw<=-2 | Disagree Tw<=-4 |
|---|---:|---:|---:|---:|---:|---:|
| Masella | 468 | 425 | 0 | 447 | 31 | 20 |
| La Molina | 390 | 315 | 0 | 635 | 20 | 53 |
| Font-Romeu | 442 | 404 | 0 | 494 | 46 | 14 |
| Arcalís | 156 | 173 | 0 | 1011 | 6 | 38 |
| Total | 1456 | 1317 | 0 | 2587 | 103 | 125 |

5360 band-hours, union 2773 (51.74%) versus ICON 1456 (27.16%).
All ICON-covered samples also covered by AROME in this capture; not
a general property. On 1456 paired samples: mean AROME minus ICON Tw
-0.19344 C; mean absolute difference 0.61031 C. Disagreement rates
103/1456 and 125/1456, not probabilities or forecast errors.
Single-hour threshold comparisons are not continuous production windows.
No observational matching, predictive skill, model promotion or changes
to H9/H10. AROME HD excluded because no usable profile in this pilot,
not because its surface forecast is universally unavailable.

PR contract tests are offline. Real replay is manual from main only,
after private preservation has completed; no Actions fallback. The
assertions reproduce the independent local calculation. No new schedule,
credentials or provider calls. No release certification.


## Four-hour thermal window starts / inicios de ventana térmica de 4 horas

Recalculado localmente desde el ZIP exacto y los perfiles originales.
Para cada estación y banda se evalúan cuatro muestras horarias
consecutivas, usando el mismo intervalo futuro común de 67 h. 64
inicios por banda, 20 bandas y cuatro estaciones: 5120 por umbral.
Cada modelo clasifica cold si las cuatro muestras válidas son <=
umbral, not_cold si las cuatro son válidas y alguna supera el umbral,
UNKNOWN si falta cualquier muestra. Un hueco temporal no se salta.
No son 5120 episodios independientes: los inicios se solapan y cuatro
muestras no certifican continuidad subhoraria ni producción real.

| Estado ICON/AROME | Tw <= -2 °C | Tw <= -4 °C |
|---|---:|---:|
| Frío/frío | 423 | 145 |
| Frío/no frío | 26 | 22 |
| No frío/frío | 51 | 59 |
| No frío/no frío | 788 | 1062 |
| Desconocido/frío | 839 | 503 |
| Desconocido/no frío | 469 | 805 |
| Desconocido/desconocido | 2524 | 2524 |
| Total | 5120 | 5120 |

1288 inicios evaluables por ambos (25.16%), 1308 adicionales por AROME
solo (25.55%), 2524 por ninguno (49.30%). En los 1288 pares completos,
desacuerdo 77/1288 (5.98%) para -2 y 81/1288 (6.29%) para -4.
Los 839/503 inicios fríos de AROME con ICON desconocido son evidencia
de disponibilidad adicional, no desacuerdo verificado.
Coincidencias frías por estación (-2/-4): Masella 87/30, La Molina
92/34, Font-Romeu 146/38, Arcalís 98/43.

Se añade al replay de #372, con tests offline y aserciones exactas
en el workflow manual main-only de restauración privada.
El cálculo local usa las mismas fórmulas de columna/interpolación
y psicrometría, sin nuevos datos. CI y replay remoto deben confirmar.
No se modifica la cobertura operativa, modelo de nieve, calibración
ni H10. No equiparar estas ventanas con la decisión de encender cañones.
