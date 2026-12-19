# Grandvalira model-provided shortwave partition replay

ES: sustituye las fracciones directas hipotéticas por directa horizontal y DHI entregadas por el proveedor, únicamente donde coinciden el modelo, ciclo solicitado, malla devuelta, hora UTC y GHI anterior a 0.01 W/m². No se afirma que la coincidencia pruebe el ciclo efectivo ni que los componentes sean observados. Cinco ZIP congelados, verificación SHA-256, CRC y hashes de respuestas. 573 activos, 72 h, tres modelos con radiación. GFS025/AROME HD sin radiación válida en el archivo original, fuera de este replay.

Se conserva el modelo geométrico de #333/#337: 5 minutos, horizonte lineal 5/10 km, cielo difuso isotrópico sobre la pendiente, reflexión de terreno fija (0.8). Se usa DNI efectivo constante inferido de directa horizontal / coseno medio horizontal; el DNI proporcionado se contrasta mediante residuo, no se añade como otro flujo. Esta decisión conserva el componente horizontal pero no reconstruye variabilidad subhoraria. Rechazo explícito si GHI positivo en noche geométrica o, para directa positiva, coseno medio inferior a 0.05 o DNI efectivo superior a 1415 W/m². Los ceros válidos se mantienen. No se extrapola ni se corrigen las lagunas.

Independent local standard-library replay completed on the verified archives (19 Dec 2026). Three model results:

| Model | Matched cell-hours | Matched cannon-hours | Accepted projection cannon-hours | Rejected projection | Direct-only loss 5km | Direct+diffuse loss 5km | Direct+diffuse loss 10km |
|---|---:|---:|---:|---:|---:|---:|---:|
| IFS025 | 372 | 35526 | 34953 | 573 | 3.479693% | 5.364533% | 5.498056% |
| AROME | 225 | 22275 | 21074 | 1201 | 3.171678% | 5.207496% | 5.367777% |
| ICON-EU | 120 | 11880 | 10890 | 990 | 3.707206% | 5.792974% | 5.965023% |

Median positive-hour direct fractions on matched request-cell support: 0.136735 / 0.226906 / 0.389865 respectively. Median absolute residual between provider DNI times mean geometric cosine and provider direct horizontal on accepted positive cannon-hours: 0.040475 / 0.038660 / 0.128463 W/m². These are sample-weighted, not independent observations. Radiative reductions are paired within each model only; coverage differs between models. No comparison to the old hypothetical scenarios on an identical mask yet.

EN: Repository implementation reuses the shared solar and partition kernels. Three tests plus exact archived CI cross-check against the independent calculation. CI pending. No new provider requests, no net radiation, longwave, melt, retention, production or operational claim. Artifacts expire; use preserved private copies for later replay rather than re-acquiring or substituting inputs. Source provider attribution inherited from the earlier archives.
