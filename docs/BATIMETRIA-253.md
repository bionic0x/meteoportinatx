# Batimetría de Portinatx: decodificación validada (#253)

> 18-12-2026. Proyecto experimental. Una batimetría ausente no significa «mar sin profundidad» ni calma.

## Qué fallaba

- El snapshot del 17-12 (run 50117737591) publicó `batimetria: error: unpack requires a buffer of 2 bytes`.
- `parse_tiff_f32` (`src/portinatx_degen.py`) leía el GeoTIFF de EMODnet sin comprobar nada. Si el desplazamiento del directorio de etiquetas caía fuera del archivo, `struct.unpack` recibía 0 bytes y fallaba con ese mensaje.
- **Reproducido** con una respuesta de 8 bytes: cabecera TIFF válida y directorio fuera del archivo. El código anterior da exactamente ese error (`tests/test_bathymetry_decode.py`).
- **No se ha podido saber qué devolvió EMODnet de verdad (UNKNOWN):** su host no está permitido en el entorno de desarrollo. Las causas compatibles son una descarga truncada, o un XML/HTML de error con los primeros bytes leídos como si fueran TIFF.

## Qué cambia

- **Antes de leer nada**, `parse_tiff_f32` comprueba:
  - si la respuesta está vacía;
  - si es XML o HTML. Si es una `ServiceException` del WCS, se extrae su motivo breve y saneado;
  - la firma TIFF;
  - que cada desplazamiento y longitud caiga dentro del archivo;
  - el tamaño de la rejilla y que el número de muestras sea exacto;
  - que no esté comprimido, que tenga una sola banda y que sea float32.
- Cualquier fallo lanza `TiffDecodeError` con el tipo de fallo en español: respuesta XML/HTML, truncada, formato no admitido o rejilla incoherente. Nunca incluye bytes del proveedor.
- EMODnet WCS no publica checksum del recurso, así que la integridad se comprueba por estructura: límites, tamaño y número de muestras.
- La última tira puede venir con relleno: se recorta. Un exceso de muestras en una tira intermedia es un error.
- `src_bathy` rechaza una rejilla cuya proporción difiera más de un 15 % de la caja pedida, o con menos de 10 celdas por lado. Una resolución distinta de la pedida se acepta, porque las celdas se recalculan con el tamaño real. También rechaza una rejilla **sin ninguna celda marina válida**. Antes, ese caso daba «prof. máx 0 m» con estado ok.
- La fuente sigue pasando por `cached_source` (TTL de 30 días). Si EMODnet falla y hay una copia buena reciente, se sirve etiquetada como «API falló (…); se usa caché de N min». Si la copia es demasiado vieja, se marca como error. La batimetría es casi estática, así que reutilizarla etiquetada es aceptable.

## Pendiente (criterio 5)

- **Sin verificar:** un `core.json` de Portinatx publicado con `batimetria` en `ok` o con un fallo explicado. Se comprueba en la siguiente publicación de Pages; no se declara corregido solo con tests sintéticos.
- Cuando se sirve la caché, `cached_source` muestra solo el tipo de excepción, sin el motivo en español. Es anterior a este cambio y afecta a todas las fuentes en caché.
- El estado de fallo sigue siendo `error`, como en el resto de conectores (`run_source`), no `UNKNOWN`. Cambiar esa convención afectaría a todas las fuentes y queda fuera de alcance.
