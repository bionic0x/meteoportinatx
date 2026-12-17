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
