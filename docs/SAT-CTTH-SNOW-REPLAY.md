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
