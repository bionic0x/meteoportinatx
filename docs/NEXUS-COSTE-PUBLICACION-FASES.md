# NEXUS · coste de publicación por fase

Evidencia real del 19/12/2026, 09 UTC, dos ejecuciones consecutivas
de Pages (registros de jobs 155731889009 y 155734215752, runs
50470846805 y 50471538177).

| Host NWP | Primera | Segunda | Total observado |
|---|---:|---:|---:|
| api.open-meteo.com | 54 | 44 | 98 |
| ensemble-api.open-meteo.com | 10 | 10 | 20 |
| previous-runs-api.open-meteo.com | 2 | 2 | 4 |
| Total | 66 | 56 | 122 |

Son intentos urllib observados, no llamadas únicas ni unidades de
facturación; no se conocen los parámetros/ciclos de cada consulta.
El disparador push de deploy incluye scripts/** y tests/**, y cada
ejecución vuelve a adquirir ambos dominios, el explorador y las zonas.
La coincidencia de host/hora no permite declarar duplicidad real.

Se añade etiqueta de fase cerrada al registro existente (sin URLs,
parámetros, claves, ubicaciones o valores arbitrarios de entorno).
Las anotaciones NWP requests by UTC hour and phase mantienen los
cinco hosts públicos aprobados. Se conservan el contador global,
las horas UTC y el contrato de recibos previo. Las filas antiguas
o sin etiqueta quedan unattributed, no se reasignan retrospectivamente.

Fases: build-validation, coastal, mountain, stage-site, pirineo-v2,
regional-zones, operator-declarations. Los subprocesos heredan la
etiqueta. No se modifican proveedores, cachés, cron, despliegues,
permisos ni cobertura de modelos. Falta observar al menos dos
publicaciones y contrastar el consumo por fase antes de recortar
adquisiciones. No se prueba redundancia exacta ni se reserva cuota.
