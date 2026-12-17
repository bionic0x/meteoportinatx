# PORTUS private research and Google Drive / Investigacion privada y Drive

2026-12-17. Owner decision: Google Drive for private durable storage; PORTUS for personal non-commercial research. No email workflow, no public redistribution. This draft does not lift #201/#203 or declare the archive operational.

## ES

El conector aislado descubre metadatos de catalogos oficiales THREDDS. El catalogo raiz y las entradas de Formentera y oleaje balear se localizaron en el portal oficial; Ibiza, circulacion local y HARMONIE constan en el indice, pero sus paginas hijas no se pudieron verificar desde el entorno de revision. Dragonera queda UNKNOWN: no se inventa una URL de boya. La FAQ oficial documenta las descargas historicas y las recurrentes de Portuscopia para ciertos productos; ello no acredita permiso universal ni cesion a cloud.

    python scripts/portus_research.py discover formentera_tide
    python scripts/portus_research.py discover baleares_wave

Para descargar un fichero NetCDF concreto mediante HTTPServer, primero comprobar su URL en la ficha oficial y las condiciones de acceso automatizado. La orden acquire exige un registro local con product, url, purpose=personal_noncommercial_research, storage=local_private_only, automated_access=true, evidence y expires_at ISO UTC. Es una declaracion del operador respaldada por evidencia real, no una concesion de derechos. No crear un registro ficticio para superar el gate. No acepta redirecciones ni URLs de la API anterior. No activa el motor, no hace QC instrumental ni calcula frescura a partir de la descarga. No se ejecuta en CI o Render. No subir datos restringidos a Drive hasta verificar que ese almacenamiento esta permitido.

Drive: la carpeta privada del titular ya existe y fue verificada con el conector de ChatGPT. No publicar su ID. La identidad OAuth de ese conector es distinta de la aplicacion propia: con drive.file, la carpeta creada por otro cliente puede no ser visible. Usar el procedimiento existente scripts/drive_setup.py y DATA-PERSIST; permitir que el cliente propio cree su carpeta si no puede acceder a la anterior. No ampliar el scope para resolverlo. La prueba debe comprobar subida, restauracion identica y cuota antes de activar GDRIVE_ARCHIVE. El workflow actual captura snapshots publicos, no el ledger privado; este ultimo requiere adaptador, almacenamiento persistente, restauracion y revision de permisos adicionales. No ejecutar datos PORTUS en runners publicos.

Criterios: CI, consulta real de catalogo, ficha exacta del producto y condiciones, prueba local de fichero pequeno autorizado, metadatos UTC/unidades/datum/QC, aislamiento de exportacion, prueba Drive real y restauracion del ledger. Mantener publicacion PORTUS suspendida.

## EN

The standalone adapter discovers official THREDDS catalog metadata, not observations. Catalog membership is not proof of data availability, freshness, permission or scientific quality. The top-level directory, Formentera and Balearic wave listings were located; several child pages were inaccessible during review. Dragonera remains UNKNOWN. The private download command requires a product-specific local permission record backed by real evidence, an exact official HTTPServer NetCDF URL and an expiry. It refuses redirects, public CI and Render, writes outside the repository, and never enables the public engine or uploads restricted data.

The owner chose Google Drive. The private folder created via ChatGPT is not automatically visible to the project's separate drive.file OAuth client. Reuse drive_setup.py, keep the minimal scope, and verify an actual upload/restore before activation. Snapshot archival is distinct from a durable private ledger. No restricted cloud copies until the applicable terms allow them.

Sources:
- https://opendap.puertos.es/thredds/catalog/catalog.html
- https://opendap.puertos.es/thredds/catalog/tidegauge_form/catalog.html
- https://opendap.puertos.es/thredds/catalog/wave_regional_bal/catalog.html
- https://www.puertos.es/servicios/oceanografia/faqs
- https://portuscopia.puertos.es/
- DATA-PERSIST.md, PR #201, PR #203 and issue #7.

## Descriptor discovery and regional buoy identities / Descriptores y boyas

The two official catalog probes on #214 and #220 reached all seven catalog roots (runs 50022224053 and 50028350864). Drive snapshot 1004Z restored independently (50027349303); this does not authorize PORTUS cloud storage.

The inspect command follows at most five linked catalogs, selects one advertised NetCDF sample by deterministic filename ordering (not newest observation), checks its exact OPeNDAP service link and reads only DDS/DAS descriptors. No arrays, time values, data download, licence inference or freshness inference. Attribute presence is not validated attribute meaning. Failed descriptor access remains UNKNOWN or DATASET_METADATA_ONLY.

    python scripts/portus_research.py inspect ibiza_tide

ES: Dragonera (WMO 6100430), Tarragona (6100280) y Valencia (6100281) aparecen en el inventario JERICO-S3 2024, p. 11, con rutas EMODnet/CMEMS indicadas. Es evidencia historica de identidad y distribucion, no prueba de entrega actual. El catalogo raiz PdE ofrece mareografos, HF y modelos; no lista estas boyas como un catalogo THREDDS de oleaje observado. Buscar por WMO en el catalogo in-situ mediterraneo, no tratar un mareografo como boya ni inventar un endpoint.

- https://www.jerico-ri.eu/download/jerico-s3_deliverables/DL6.10_JERICO-S3_D6.10_Data-Management-plan-for-multidisciplinary-coastal-data.pdf (table text p. 11; visual check unavailable)
- https://data.marine.copernicus.eu/product/INSITU_MED_PHYBGCWAV_DISCRETE_MYNRT_013_035/description
- https://instac.nowsystems.eu/dashboard/

Next gates: station metadata and coordinates, product licence and local acquisition rights, exact observation time, sampling interval and variable-specific QC flags, datum for level, no fill values, same location/window/unit for model pairing. Different distributors of the same physical buoy are one observation family. No direct Portinatx extrapolation. No automated capture or data upload enabled.
