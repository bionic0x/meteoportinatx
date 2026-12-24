# Recibos congelados

Copias exactas de artefactos de GitHub Actions que las auditorías de la 0.8.0 fijan por SHA-256.
Se versionan porque GitHub los borra (los primeros, el 26-12-2026) y sin ellos la CI fallaría.
`scripts/geo_obs_frozen_receipts.py` los lee; cada auditoría sigue comprobando su tamaño y su SHA-256.
No contienen ráster originales, credenciales ni datos personales. El 17331307659 menciona dos rutas relativas
del archivo privado, sin identificadores de acceso. No se editan.

| Artefacto | Contenido | Ejecución |
|---|---|---|
| 17318764128, 17319008765, 17319167614, 17319475700, 17319546531, 17319595411 | Áreas agregadas de nieve (CLMS FSC), arbolado (TCD) y calidad en tres estaciones, 7 y 15-12-2026 | 50511239868 |
| 17323050605 | Contraste radiométrico Sentinel-2 L2A del 15-12-2026: huellas y resumen | 50520100322 |
| 17331307659 | Recibo de lectura Sentinel-2 L1C: huellas y resumen | 50542210862 |
| 17311445270 | Previsión de Open-Meteo (modelo ECMWF) en dos puntos del Pirineo, con nevada y radiación, y relieve derivado de cuatro estaciones | 50491080172 |
| 17490173412 | Identidad y huella de un albedo MODIS (MCD43A3, 1-3-2025) descargado por el proyecto; sin valores | 50923206366 |
| 17323541279 | Control retrospectivo de la nubosidad prevista por AROME (Open-Meteo, modelo de Météo-France): Grandvalira 10-12 y Masella 12-12-2026; la petición de Masella del 10-12 falló y consta como desconocida. Con sus metadatos de GitHub en `17323541279.metadata.json` | 50520983527 |

Son datos retrospectivos de un piloto: no validan la nieve real ni son un aviso.

## Atribución

- Generated using European Union's Copernicus Land Monitoring Service information (nieve FSC y arbolado TCD). Datos modificados: recortados y agregados. DOI de cada producto: pendiente de fijar en la revisión de licencias.
- Contiene datos modificados de Copernicus Sentinel 2026.
- Límites de estaciones: © colaboradores de OpenStreetMap, ODbL (openstreetmap.org/copyright).
- Previsiones: Open-Meteo.com, CC BY 4.0 (creativecommons.org/licenses/by/4.0), con modelos de ECMWF y Météo-France.
- Relieve: Copernicus DEM GLO-30 © DLR 2010–2014 and Airbus Defence and Space GmbH 2014–2018, provided under Copernicus by the EU and ESA.

La revisión formal de licencias de la 0.8.0 sigue pendiente; este texto no la sustituye.
