# GEO-OBS · revisión de licencias para la 0.8.0

**No es asesoramiento jurídico.** Es una revisión técnica de cumplimiento, hecha el 24-12-2026, que señala condiciones, huecos y a quién preguntar. No autoriza publicar, desplegar ni etiquetar nada.

El detalle por fuente y por línea está en [`licence-review-0.8.0.json`](datos/geo-obs/licence-review-0.8.0.json), con su [esquema](../schemas/geo-obs-licence-review.schema.json). Las reglas que impiden un PASS indebido están en `tests/test_geo_obs_licence_review.py`.

## Resultado por línea

Ninguna línea está en PASS ni lista para la aceptación del titular. PARTIAL significa que el texto que rige la fuente principal se ha leído de primera mano y no deja derechos UNKNOWN ni conflictos abiertos.

| Línea | Veredicto | Lo que más pesa |
|---|---|---|
| STAC_METADATA | PARTIAL | Los dos recibos no llevan atribución; términos de CDSE sin leer |
| FSC_TCD_CLD_QA | PARTIAL | Atribución CLMS incompleta (falta el DOI); un agregado no la lleva |
| SAR_SWS_WDS | PARTIAL | Los recibos no llevan aviso CLMS ni Sentinel |
| SCL_NATIVE | BLOCKED | Aviso legal Sentinel sin leer; el resultado openEO se declara «proprietary» |
| NDSI | BLOCKED | Lo mismo que SCL_NATIVE |
| CMEMS_SST | BLOCKED | Licencia CMEMS sin leer |
| H10_H11_SOO | BLOCKED | El aviso del SMN de Andorra no dice nada de reutilización; ODbL sin clasificar; ECMWF sin leer |
| ALBEDO | BLOCKED | No hay salida que revisar |
| LST | BLOCKED | No hay salida que revisar |

## Qué se leyó y qué no

- **Leído de primera mano:** política CLMS, licencia COP-DEM-GLO-30-F, página de derechos de OpenStreetMap, ODbL 1.0, aviso legal de Meteocat, aviso legal del SMN de Andorra, aviso legal del ICGC, preguntas frecuentes de CDSE y metadatos de los catálogos STAC y CMR.
- **Aviso legal Sentinel:** la conexión falló en cuatro intentos (502 al abrir el túnel). Las preguntas frecuentes de CDSE reproducen las fórmulas de atribución, pero no el resto del aviso.
- **Licencia CMEMS:** el servidor respondió solo con una comprobación JavaScript, que no se rodeó.
- **NASA:** Earthdata devolvió 403 y LP DAAC 503. Solo se leyeron los metadatos de CMR, que enlazan la política de uso para MOD11A1 y MCD43A3 y no dan condiciones para VNP21A1D.
- **Sin leer por no estar abierto el host:** términos de CDSE, ficha del conjunto XEMA en el portal de la Generalitat, ECMWF, NOAA, Météo-France y EnviDat.

`SEARCH_SUMMARY` indica que solo se vio un resumen de buscador. `REPO_DECLARED` indica que el único apoyo es lo que ya decía el repositorio. Ninguno de los dos basta para PASS.

## Textos de atribución

- **CLMS, producto derivado:** «Generated using European Union's Copernicus Land Monitoring Service information; <DOI>». DOI en el JSON. El catálogo no da DOI para TCD ni TCDCL: UNKNOWN.
- **Sentinel modificado:** «Contains modified Copernicus Sentinel data [Year]».
- **DEM adaptado:** «produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved». Se añade: «The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30».
- **OpenStreetMap:** «© OpenStreetMap contributors», indicando ODbL con enlace.
- **CMEMS, producto derivado (por confirmar):** «Generated using E.U. Copernicus Marine Service Information; https://doi.org/10.48670/moi-00172».

## XEMA

`src/pirineo.py` recogía solo la parte permisiva del aviso de Meteocat y `src/knowledge_base.py` solo la cautela. El aviso leído contiene las dos cosas:

- La información no sujeta a propiedad intelectual se puede reutilizar sin alterarla ni desnaturalizarla, citando la fuente y la fecha de la última actualización.
- Extraer partes sustanciales de sus bases de datos, o hacerlo de forma sistemática, está prohibido sin licencia.

Los dos archivos describen ahora el mismo estado. La ambigüedad **no está resuelta**: falta leer la licencia de la ficha del conjunto `nzvn-apee`. No se ha cambiado lo que publica el sitio; seguir publicando esas lecturas es decisión del titular.

## Qué falta para cerrar

1. **Titular:** guardar desde un navegador el aviso Sentinel, los términos de CDSE, la licencia CMEMS y la ficha XEMA, y aportar los archivos en privado para leerlos y anotar su SHA-256.
2. **Titular:** pedir por escrito al SMN de Andorra las condiciones de reutilización.
3. **Titular, con consejo jurídico si se publica:** decidir si las particiones por estación son base de datos derivada u obra producida según la ODbL.
4. **Código:** completar la atribución en las salidas que el JSON marca PARTIAL o MISSING.
5. **Personas:** verificación por alguien distinto del autor y aceptación del titular, línea por línea.

## Huellas

`sha256` es la huella de los bytes descargados. En las páginas HTML dinámicas (CLMS y OpenStreetMap) esos bytes cambian en cada descarga, así que `text_sha256` guarda la del texto visible, que coincidió en dos descargas. Esta es la receta: quitar los bloques `script`, `style`, `svg` y `nav`; convertir en salto de línea `br` y los cierres de `p`, `li`, `h1`–`h6`, `div` y `tr`; quitar las demás etiquetas; decodificar entidades; unir espacios, tabuladores y espacios duros en uno; unir líneas vacías; y añadir un salto final. No se guardan copias de los documentos.

La prueba comprueba que el fragmento citado sigue en cada archivo de salida, no que el número de línea sea exacto.
