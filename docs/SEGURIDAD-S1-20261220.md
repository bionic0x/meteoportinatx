# S1 · separación de publicación A1 y pruebas de PR

Base auditada: `79c9c648741cce05a58d11668847d7a78a7401d3` (20-12-2026).
Relacionado: #259 y #500. No sustituye una auditoría de configuración de GitHub.

Los seis workflows históricos ya tenían un guardarraíl en el job publish. Esta revisión elimina además el disparador pull_request de los seis flujos de escritura. Los tres manuales conservan workflow_dispatch en main; los tres programados conservan su cron exacto y workflow_dispatch en main. La preparación también queda acotada a main. Los tests offline siguen en CI unificada, incluida la regresión de guardas. Se retira la rama de recuperación PR de a1-ensemble-archive, que queda inalcanzable sin dicho disparador; los scripts, artefactos originales, Releases y recibos permanecen intactos. Las reproducciones históricas siguen siendo posibles con los scripts existentes y copias verificadas.

## Límites y decisiones pendientes

- No se ha modificado ninguna configuración de repositorio, rama, etiqueta, entorno, secreto, permiso de proveedor ni autorización CNP.
- El inventario actual contiene 211 archivos workflow; la revisión de contenido se limita a los seis de #259 y los guardarraíles legacy ya identificados. No constituye un veredicto global.
- API branches/main: protected=false; rulesets: []. Falta una barrera independiente del YAML editable por una rama con escritura. Propuesta para el titular: ruleset main con PR obligatorio y sin force-push/borrado, reglas de etiquetas archivo-*, y entorno de publicación restringido a main con credenciales de escritura protegidas; preservar la operación recurrente antes de activar revisores obligatorios. No prometer que un environment protege un GITHUB_TOKEN de escritura concedido por otro job.
- Las pruebas estáticas son una regresión de los archivos versionados, no un control administrativo. No cierran H02/H03, ni prueban las políticas de entornos.
- H04 (artefactos fijados), H08 (AEMET en PR) y demás hallazgos quedan fuera de este cambio. No se modifican cron ni cuotas de proveedores.
