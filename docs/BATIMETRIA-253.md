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

## Causa real (verificada el 18-12 contra el servicio)

- Con acceso a `ows.emodnet-bathymetry.eu`, la petición WCS 1.0.0 devuelve un XML de 506 bytes: `ows:ExceptionReport` con «Could not understand version:1.0.0». **EMODnet ya no admite WCS 1.0.0.** Esos primeros bytes (`<?xm…`), leídos como TIFF, producían el «unpack requires a buffer of 2 bytes» publicado.
- `GetCapabilities` anuncia 2.0.1, 1.1.1 y 1.1.0. Con WCS 2.0.1 (`coverageId=emodnet__mean`, `subset=Lat(…)&subset=Long(…)`) devuelve un GeoTIFF float32 sin comprimir de 211×153 celdas, que el decodificador lee sin cambios.
- El servicio **no admite reescalado** (`scaleSize` y `SCALEFACTOR` dan HTTP 502), así que se pide la resolución nativa y se muestrea la celda más próxima a la configurada (0,002°, 110×80). Se conservan los valores medidos (no se mezclan costa y mar) y el tamaño publicado no crece.
- Resultado en vivo: `batimetria` → `ok`, «EMODnet DTM 110×80 a 0.002° · prof. máx 521 m».
- El decodificador lee ahora también `ows:ExceptionText`, así que un fallo futuro del servicio publicará su motivo real.
- **SUPUESTO:** el GeoTIFF de 2.0.1 se ajusta a la rejilla nativa de EMODnet. Su caja puede desplazarse menos de una celda nativa (~100 m) respecto a la pedida, y la georreferencia publicada mantiene la caja configurada.

## Servicio intermitente y caché en el despliegue (18-12)

- La primera publicación con WCS 2.0.1 (run 50295000127, `56d2baf`) salió con «HTTP Error 502: Bad Gateway» de EMODnet. Al repetir la petición desde el entorno de desarrollo: 1 fallo y 2 aciertos en 3 intentos. **El servicio es intermitente** (OBSERVADO).
- `deploy.yml` solo conservaba entre ejecuciones la caché del relieve del Pirineo, así que la batimetría se descargaba siempre de cero y cualquier 502 la dejaba en error.
- Ahora `deploy.yml` restaura y guarda también `portinatx_state/cache/batimetria.json`, con datos públicos de EMODnet y sin nada sensible, mediante una clave nueva por ejecución y `restore-keys` para recuperar la última copia buena.
- `cached_source` ya hacía lo correcto con esa copia:
  - dentro del TTL de 30 días la sirve como «caché N min», sin pedirla a EMODnet;
  - después, si EMODnet falla, la sirve como «API falló (…); se usa caché de N min»;
  - si tiene más de 180 días, publica error.
- Sin ninguna copia, sigue publicando el error explicado, nunca un mar sin profundidad.

## Pendiente (criterio 5)

- **Sin verificar:** un `core.json` de Portinatx publicado con `batimetria` en `ok` o con un fallo explicado. Se comprueba en la siguiente publicación de Pages; no se declara corregido solo con tests sintéticos.
- Cuando se sirve la caché, `cached_source` muestra solo el tipo de excepción, sin el motivo en español. Es anterior a este cambio y afecta a todas las fuentes en caché.
- El estado de fallo sigue siendo `error`, como en el resto de conectores (`run_source`), no `UNKNOWN`. Cambiar esa convención afectaría a todas las fuentes y queda fuera de alcance.
