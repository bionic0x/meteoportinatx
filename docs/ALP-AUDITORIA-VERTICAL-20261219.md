# ALP · Auditoría vertical reproducible de dos pilotos, 18–19 diciembre 2026

Estado: experimental. NO GO para promoción operacional. Comparación offline del
19/12/2026; no se ha adquirido ninguna respuesta nueva del proveedor.

## Evidencia archivada

* ALP regional single-run, ejecución [50309732112](https://github.com/bionic0x/meteoportinatx/actions/runs/50309732112),
  artefacto 17232229862, SHA-256 ZIP
  `151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f`.
  CRC íntegro, 15/15 SHA-256 de respuestas coinciden con receipt.json.
* Grandvalira native pilot, ejecución [50323395023](https://github.com/bionic0x/meteoportinatx/actions/runs/50323395023),
  artefacto 17238805970, SHA-256 ZIP
  `6ac77bf833a03c27b0abec2804e33f0cfcc8c33dbd1dc30aa44b54f394a84777`.
  CRC íntegro, 23/23 SHA-256 de respuestas coinciden con receipt.json.

38 respuestas verificadas de 40 ubicaciones/modelo previstas. Una respuesta
ECMWF Masella y una AROME HD Grandvalira no disponibles; no se imputan cero
horas válidas como si fueran respuestas adquiridas. La identidad de ciclo
sigue CAPTURED_UNATTESTED cuando el proveedor no atestigua el ciclo real.
No se publican de nuevo los cuerpos originales. Las cifras de cobertura
son las de los recibos, agregadas offline, no un nuevo cálculo de habilidad.

## ALP: bandas de altitud con alguna hora válida / 20

| Modelo | Masella | La Molina | Font-Romeu | Arcalís |
|---|---:|---:|---:|---:|
| ECMWF IFS025 | UNKNOWN | 0 | 16 | 19 |
| ICON-EU | 18 | 15 | 17 | 6 |
| AROME estándar | 19 | 15 | 18 | 7 |
| AROME HD | 0 | 0 | 0 | 0 |

Bandas 1600–2550 m, 50 m. ECMWF 64 horas futuras; regionales 67.
En 2000 m: ECMWF Font-Romeu/Arcalís 64/64, La Molina 0/64,
Masella UNKNOWN. ICON-EU Masella/La Molina/Font-Romeu 26/67, Arcalís
0/67. AROME estándar 47/67 en esos tres puntos, Arcalís 0/67.
Las bandas no son pistas reales, ni basta una sola hora válida para
declarar cobertura completa.

## Cobertura temporal y vertical conjunta

| Modelo | ALP: banda-horas válidas / evaluables | Grandvalira: banda-horas válidas / evaluables |
|---|---:|---:|
| ECMWF IFS025 | 2240/3840 (3/4 ubicaciones) | 4650/7812 (6/6 celdas) |
| ICON-EU | 1456/5360 (4/4) | 1248/8190 (6/6) |
| AROME estándar | 2773/5360 (4/4) | 2160/8190 (6/6) |
| AROME HD | 0/5360 (4/4) | 0/6825 (5/6) |

Grandvalira usa 21 bandas 1650–2650 m y seis celdas, no cañones o pistas.
Los denominadores son banda-horas de respuestas devueltas, no todos los
horizontes previstos; no comparar porcentajes entre zonas como habilidad.
Los métodos de presión de ambos pilotos no son idénticos.

## Comprobación directa de los campos brutos

Cada respuesta tiene 72 posiciones horarias. Recuento de valores numéricos
en cada respuesta adquirida (sin confundir con horas futuras válidas):

| Modelo | T2m | Td2m | Presión superficial | T850/T700 | T800/T750 |
|---|---:|---:|---:|---:|---:|
| ECMWF IFS025 | 72 | 72 | 72 | 72/72 | 0/0 |
| ICON-EU | 31 | 31 | 31 | 31/31 | 0/0 |
| AROME estándar | 52 | 52 | 52 | 52/52 | 0/0 |
| AROME HD | 52 | 52 | 0 | 0/0 | 0/0 |

Patrón observado en las respuestas de ambos pilotos, no una especificación
del proveedor. En AROME HD también hay datos de superficie: ausencia de
perfil no equivale a ausencia total del modelo. El método vertical exige
anclaje superficial y campos T/HR/altura válidos; no extrapolar ni sustituir
presión ausente con una atmósfera estándar en la salida operacional.

## Decisión científica y próximos experimentos

1. Priorizar una adquisición nativa de perfiles ECMWF en los niveles
   intermedios que faltan (T, humedad y altura geopotencial, misma emisión,
   validez, malla y unidades); congelar las respuestas originales. No usar
   las nuevas pruebas GRIB de radiación #345 como si ya fueran perfiles.
2. Contrastar AROME estándar y HD mediante inventario de variables por ciclo
   y coordenada, incluyendo horizonte útil, terreno y presión. Evaluar
   AROME HD por separado como superficie experimental, no como perfil.
3. Reproducir con el mismo relieve y denominadores, sin aumentar MAX_GAP
   de 1500 m en producción; probar otras hipótesis solo en sombra. No
   promocionar ningún modelo por disponibilidad sin observaciones.
4. Vincular después con H10/H9 prospectivo, presión XEMA verificada y
   observaciones independientes de espesor/SWE. Mantener
   operational_release_ready=false.

No se ha alterado el motor, la programación, permisos, cobertura nominal
ni la metodología de interpolación. La prueba offline ha comprobado hashes
de respuestas y recuentos de campos, no autenticidad criptográfica del
proveedor ni skill; falta restauración reproducible de los pilotos cuando
caduquen los artefactos. No se cambia el umbral físico ni se infiere nieve
producida a partir de ventanas Tw.
