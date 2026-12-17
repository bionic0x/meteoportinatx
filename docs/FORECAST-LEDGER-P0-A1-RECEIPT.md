# A1.2c — Primer recibo real y cola de revisión

17-12-2026. **No es un manifiesto activo. G1 PENDING.**

Recibo agregado extraído del log de [run 50017287322](https://github.com/bionic0x/meteoportinatx/actions/runs/50017287322), job 154181525598, commit 0aeec8e2b2b648ec976605cc0432ba5180eb70df. Se conserva el hash del log recibido y el informe JSON completo de contadores, no mediciones meteorológicas ni PDF originales. El recibo no acredita restauración externa ni identidad criptográfica del proveedor. Datos Météo-France BASE/HOR, Licence Ouverte 2.0.

Ventana fija de etiquetas UTC 12/12 09:00 a 15/12 09:00 (fin excluido); 72 por variable; 7/12 estaciones con observaciones, 19 combinaciones superan 58/72, 1368 observaciones Q1 sumando T/RR1/FXI3S sin contar FXI otra vez. Cinco reservas sin etiquetas en la ventana. Los dos departamentos se recuperaron con el fichero 2025–2026 tras fallar 2026–2027. Las siete fichas recuperadas tienen hash, pero no se conservaron bytes en un almacén externo. Los cinco fallos de ficha son UNKNOWN.

| Código | T | RR1 | FXI3S | Ubicación |
|---|---:|---:|---:|---|
| 09024004 Aston | 72 | 72 | 72 | coincide |
| 09099001 Cos | 72 | 72 | 72 | coincide |
| 66082004 Formiguères | 72 | 72 | 72 | coincide |
| 66202001 Targasonne | 72 | 72 | 72 | coincide |
| 66194002 Serralongue | 72 | 72 | 72 | coincide |
| 66067402 Puigmal | 72 | 0 | 72 | **conflicto** |
| 66204400 Canigou | 72 | 0 | 72 | coincide |

Puigmal: catálogo 42.384667, 2.095333, 2471 m; CSV de la muestra 42.380667, 2.095333, 2461 m. Diferencia ~445 m y -10 m. No sustituir automáticamente coordenadas ni altitud. Confirmar versión de emplazamiento con ficha de mismos bytes. Un CSV actual no prueba por sí solo el historial del sensor. Tolerancias de auditoría propuestas: 25 m horizontal y 2 m vertical; no son umbrales de skill.

La ficha de Aston indexada muestra anemómetro histórico a 10 m, pero la altura del ultrasónico vigente no está consignada en el texto consultado. Formiguères tiene mástil de 10 m, no necesariamente altura del sensor actual. Targasonne tiene cambio de emplazamiento en 2017 y alturas sin aclarar. No convertir alturas nominales ni columnas vacías en metadatos verificados. Las fichas oficiales están bajo Licence Ouverte 2.0: https://www.data.gouv.fr/datasets/fiches-dinformations-sur-les-stations.

`python src/ledger_station_review.py` genera una cola de 51 combinaciones bloqueadas, con contadores y distancias. `--review-sheets` recupera únicamente las siete fichas ya recibidas y compara los hashes; extrae líneas relevantes con pdftotext -layout para revisión, nunca admite automáticamente ni infiere valores ausentes. Si cambian bytes se exige un nuevo recibo. Este procedimiento no conserva originales fuera del job; para ello usar --private-dir del probe y copia externa. El workflow separado es de solo lectura y no solicita series XEMA/AEMET.

Priorizar 5 estaciones completas en revisión por T/RR1, 2 nivôses para T y eventualmente racha; Puigmal bloqueada por discrepancia. FXI3S requiere todavía comprobar altura, ventana y STATUS_FXI3S (no capturado en el primer probe), además de equivalencia NWP. No confundir 1368 observaciones retrospectivas con pares prospectivos. Ni G0, G1, G2 ni G3 se certifican con este recibo.
