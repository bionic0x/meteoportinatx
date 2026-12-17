# P0 — Ax desacoplado de la publicación de MeteoPortinatx

Fecha: 17 de diciembre de 2026. Seguimiento de #248.

- La publicación de Portinatx y Pirineos deja de esperar la construcción Ax experimental.
- Dos exports independientes y secuenciales, acotados por etapa (12 min / 16 min); un fallo sigue impidiendo publicar la instantánea, y se registra su duración en GitHub Actions.
- Se preservan las comprobaciones de frescura (hasta 4 h), existencia de ambos core.json, privacidad y fidelidad de archivos publicados.
- El explorador Ax se construye en workflow independiente, programado, bajo demanda o al cambiar sus propias fuentes; se conserva como artefacto experimental durante 7 días.
- El enlace Ax de la web permanece oculto si el explorador no está disponible. Este cambio no publica una nueva versión de Ax ni garantiza continuidad de las capturas.
- Pendiente para cerrar #248: medir edad p95 por dominio, cron de 7 días, prueba de dos publicaciones consecutivas y latencias individuales por proveedor. La separación reduce el camino crítico pero no convierte GitHub Pages en un servicio de nowcast continuo.
