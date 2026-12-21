# Replay de octubre y diciembre 2026

Trabajo experimental. Ningún proceso publica avisos ni sustituye el albedo de producción.

## Portinatx

En scripts, ejecutar sat_cells_oct19.py con HOUR igual a 4, 5 y 6. Para cada línea CELLS extraer la marca ISO y el JSON como clave y valor de Pares-LI.json. Ejecutar sat_ctth.py con su salida estándar en CTTH.txt, y después sat_ctth_match.py. Requiere el entorno de Satpy con eumdac, scipy, pyproj y netCDF4. Los secretos de EUMDAC se leen del entorno. Los datos originales se procesan en memoria.

La altura es la recuperación satelital de EO:EUM:DAT:0681. Se usa el ángulo x negativo para longitudes orientales y se conserva la muestra especular como diagnóstico. Los campos del producto se conservan sin atribuir categorías de confianza a sus códigos. Se exige altura física y presencia de metadatos. Cada posición se interpola con movimiento aparente, usando altura constante del final del par. La asignación es espacial y provisional. sat_lineage.link solo enlaza entre escenas contiguas con movimiento verificado, candidato único y sin conflicto. Los cortes de identidad y la sensibilidad al radio deben quedar visibles.

## Pirineo

Desde scripts, sat_bands.py precisa EARTHDATA_TOKEN, h5py, pyhdf, rasterio, numpy y requests. Registra cada fallo y devuelve error si faltan productos. La alternativa sat_ski_areas.py usa shapely 2 y pyproj. Calcula la intersección exacta de centros SCL 4, 5 y 11 para las dos fechas y cuenta los de clase 11 en cada una. Usa GLO-30 muestreado en el centro y los polígonos OSM del repositorio. La clasificación incluye nieve y hielo. No mide espesor, apertura ni superficie esquiable. Las zonas de 150 m alrededor de las estaciones XEMA se tratan por separado. Conservar los estados de validación del proveedor.

Para sat_optical.py, generar optical-targets.json con los nombres de dominio OSM como claves y las dos escenas de cada línea OBS SRC en orden cronológico por dominio. Excluir las estaciones puntuales. La combinación de bandas de Liang adaptada a Sentinel-2 es un indicador de sensibilidad sin corrección topográfica ni BRDF. No usarlo como albedo MODIS. La reflectancia utiliza escala y desplazamiento de cada activo Earth Search.

sat_h10_surface.py solo estima la componente de onda corta de H10 con soporte regional y fecha coincidentes. Los mínimos de píxeles, cobertura y concordancia entre Terra y Aqua son decisiones de investigación. No usar para corregir pistas, inferir polvo ni extrapolar en el tiempo.

## Control independiente

En el muestreo del 19 de octubre los campos delta_longitude y delta_latitude sumados literalmente en grados producen discrepancias superiores a 40 km con la intersección WGS84. La versión esférica y WGS84 difieren menos de 10 m en la muestra. Conservar ambos diagnósticos. No aplicar dos veces el paralaje. Interpretación de los desplazamientos del proveedor pendiente de resolución. Los resultados de LI son hipótesis geométricas y no deben disparar alertas. sat_ray_check.compare marca discrepancias mayores de 2 km, un umbral de investigación.

sat_modis_resorts.py calcula las medianas de Terra y Aqua en la misma intersección de píxeles de nieve y con albedo válido dentro de cada polígono. El contraste energético usa 100 W/m² de radiación incidente como unidad de comparación. No representa una simulación validada del manto.


## NASA · Decodificación nativa y control de soporte (22 diciembre 2026)

Testigo independiente de originales privados restaurados desde Drive, run 50923206366. No descargas nuevas del proveedor. El decodificador Linux HDF4 SD (`libmfhdfalt`) y HDF5 offline revalida tamaño y SHA256 antes de procesar. Script archivado `MeteoPortinatx-NASA-semantic-audit.py`, SHA256 `9e7e75e5a1648d556a17a42f34ecc15135e7c5cfe2ec182591bfa8fa412f8cc1`; recibo `MeteoPortinatx-NASA-semantic-audit-20261222.json`, SHA256 `5d0e81135dd1cec65ab203e941096d49d0a057efef05466573fc2157a751b764`. Ambos privados y comprobados mediante metadatos de Drive. No datos originales, rutas de archivo privadas ni IDs de Drive en Git.

- VIIRS VNP10A1, SHA256 `63e116e4fac7296d34b1be7ef490bf5078df314f416f297a0c132f3c7c8581a5`, 10 041 161 bytes. 3000×3000, NDSI int16 escala .001, NDSI_Snow_Cover uint8 0–100; códigos especiales separados de valores físicos. 1 874 026 valores 0–100; 1 778 716 con NDSI válido y Basic_QA 0/1; 167 729 positivos dentro de esa intersección. 437 272 tienen bits de algoritmo no nulos: no se interpretan automáticamente como nieve fiable. 4 664 246 nube. NDSI no equivale a fracción de superficie nival.
- MODIS MCD43A3, SHA256 `8a8d268e007f12ff3d6b933c18dde343d5285a1f06b2a796947894db0a89406e`, 96 585 423 bytes. Inventario 30 SDS, decodificadas tres capas shortwave BSA/WSA/mandatory QA; 2400×2400, escala .001, offset 0, fill 32767 (QA fill 255). 4 139 101 válidos para cada albedo en rango físico 0–1; 1 829 991 en soporte común estricto QA=0. Medianas BSA .139, WSA .138. QA distintos de 0 se conservan, no se confunden con fill.
- Ambos h18v04: sinusoidal, radio 6371007.181 m, límites x 0–1111950.519667 m, y 4447802.078667–5559752.598333 m. No cubre Portinatx. La fecha nominal 2025-03-01 no certifica soporte temporal común: CoreMetadata.0 de MODIS declara 2025-02-21 a 2025-03-08. No remallado ni unión por polígono, sin comparación simultánea con XEMA, sin calibración H10 ni promoción física.
- IMERG HTTP403: NASA exige autorización de la aplicación NASA GESDISC DATA ARCHIVE (https://gpm1.gesdisc.eosdis.nasa.gov/data/). Confirmar en cuenta Earthdata y revisar host exacto/estado del token sin revelar credenciales; no es prueba de causa única. No alterar whitelist, no reenviar bearer a otro host, no reintentar 403 automáticamente.
- SMAP: conservar cap 128 MiB del original. NSIDC confirma servicio de subsetting de variables y área para SPL4SMGP (https://nsidc.org/data/user-resources/help-center/what-data-subsetting-reformatting-and-reprojection-services-are-available-smap-data). Diseñar un único subconjunto por dominio, identidad granule/collection/revision y soporte UTC fijos, humedad superficial y zona radicular más coordenadas y QA cuando existan; verificar capacidades y nombres exactos en colección antes de ejecutar. Límite propuesto 32 MiB/resultado, una petición por dominio, ningún fallback a granule completo. Guardar request+metadatos+hash+readback como derivado, nunca etiquetar como original nativo. Sin peticiones SMAP ejecutadas en esta intervención.
