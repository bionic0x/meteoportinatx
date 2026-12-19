# ALP · inventario de niveles de IFS Open Data

19/12/2026, auditoría local del artefacto 17306374615 de
[run 50480979539](https://github.com/bionic0x/meteoportinatx/actions/runs/50480979539).
SHA-256 del ZIP a4164710272131e531a1e8360e38313b8f7f779b280638b5a5b631fb436601be,
CRC íntegro. Ciclo 18/12 06 UTC, IFS 0.25°, oper/fc, +9 y +12 h.

| Plazo | Filas del índice | SHA-256 índice |
|---|---:|---|
| +9 h | 191 | 608b71eccbf797bc6b782c3d29c7fc77eb6251a7a01397db24dab58c9affe337 |
| +12 h | 191 | 17853ed6103309fa3c8d9e4d5f2b40825aca7221e0c5077ccb681eb6e17173ff |

Ambos índices contienen exactamente los mismos 14 niveles para t, r, q,
z y gh: 10, 50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 850,
925 y 1000 hPa. No aparecen 650, 750 ni 800 en ninguno de estos cinco
parámetros. No se han descargado ni decodificado los campos de presión.
La ausencia en estos índices no demuestra ausencia en otros productos,
emisiones o niveles de modelo.

Por tanto, el archivo nativo abierto no resuelve por sí solo el salto
850–700 hPa ya detectado en ALP. La falta de esos campos no prueba un
error de Open-Meteo. El catálogo del conjunto completo IFS (Set I)
sí incluye 800 hPa, además de 900 y 950, para análisis y pronóstico;
750/650 no figuran en esa tabla. Acceso, licencia, disponibilidad,
coste y compatibilidad de malla/ciclo pendientes de verificar.
ERA5 contiene 800/750/650 hPa, pero es reanálisis retrospectivo,
no sustituto de previsión prospectiva. Los niveles híbridos nativos
son otra vía de investigación, no disponibilidad demostrada.

Fuentes oficiales:
- https://www.ecmwf.int/en/forecasts/datasets/open-data
- https://www.ecmwf.int/en/forecasts/datasets/set-i
- https://confluence.ecmwf.int/pages/viewpage.action?pageId=321005572

Decisión: conservar MAX_GAP=1500 m y NO_VERTICAL_COVERAGE en producción.
Priorizar un piloto autorizado de 800 hPa o niveles híbridos, con T,
humedad y altura de la misma emisión, malla y plazo. No mezclar ERA5
ni productos diferentes como si fueran el mismo pronóstico. El nuevo
script/CI reproduce el inventario a partir del ZIP exacto, sin consultar
el proveedor, sin credenciales meteorológicas ni cambios del motor.
Si expira el artefacto, recuperar una copia privada exacta o declarar
UNKNOWN; no reemplazar por un ciclo distinto. Sin skill, sin certificación.
