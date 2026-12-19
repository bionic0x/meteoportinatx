# ALP · resultado verificado IFS 0.1° vs 0.25°

Evidencia real del 19/12/2026, [run 50488193443](https://github.com/bionic0x/meteoportinatx/actions/runs/50488193443),
artefacto 17309379996, ZIP 5813 bytes, SHA-256
`9155a20a81a303030e2ee48a0a070e778edcaa8e3ace2e29302953a4f12e8eb3`.
Descarga independiente: tamaño, SHA-256 y CRC coinciden. Los dos
índices incluidos coinciden con sus hashes en receipt.json.

Ciclo 18/12/2026 06 UTC, IFS oper/fc, plazos +9/+12. Dos índices
0.1° válidos, 140 filas cada uno; cinco parámetros de presión t, r, q,
z y gh. En ambos plazos, los cinco tienen exactamente los 14 niveles
10, 50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850, 925, 1000 hPa.
Misma lista que el producto 0.25° de referencia, no se añade ningún nivel.
650, 750 y 800 hPa ausentes en ambos índices. No se descargan ni
decodifican valores de los campos, ni se afirma mayor skill.

| Plazo | SHA-256 índice 0.1° |
|---|---|
| +9 h | 0e08e770f839964f013b289c5b71b8a78d6b87e665dbd9acd4668efdd9ce5b68 |
| +12 h | 217d6c8aee942424969c29d59dd657cf5aa62a60f7b574101e6059712ea1c035 |

La ejecución original de #355 pasó el piloto real; CI unificada falló
por dependencia directa de un artefacto temporal. La revisión de la
rama a 1de5792 separa los tests PR de la consulta real (manual,
main-only, opt-in, restauración privada de la referencia).
No se deben confundir los 404/429 de fixtures con los dos índices
reales INDEX_VERIFIED.

Este cambio registra el ZIP original en la lista de preservación
privada, namespace ifs-pressure, reusando el flujo opt-in de main.
No se cambia un hash anterior ni se publica el cuerpo del índice.
Verificar la lectura posterior real después de fusionar; hasta entonces,
la copia privada no se afirma existente. Caducidad del artefacto original:
18/01/2027. Tras preservar, recuperar con
`python scripts/alp_radiation_preserve.py --restore 17309379996 --out /tmp/ifs-01-index.zip`.
La restauración no consulta Actions ni ECMWF. Ninguna nueva petición NWP.

Decisión: no reiterar el piloto sobre el mismo ciclo. La mayor resolución
horizontal del producto abierto puede merecer un estudio de terreno
separado; no resuelve el salto vertical 850–700 hPa en esta captura.
Mantener MAX_GAP=1500 m y NO_VERTICAL_COVERAGE. Investigar Set I/model
levels con acceso autorizado y evaluar AROME estándar en paralelo.
No modificar producción ni contratar distribución.
