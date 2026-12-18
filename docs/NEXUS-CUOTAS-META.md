# NEXUS · primera puerta de cuotas en metaanálisis

El metaanálisis de 15 días registra un HTTP 429 real y calcula una
fecha no anterior a la cual volver a consultar ese endpoint, a partir de
Retry-After (segundos o HTTP-date). Sin cabecera válida se usa una pausa
local de 15 minutos. El máximo de 24 h es una política de seguridad, no
un dato de Open-Meteo. Los plazos se calculan respecto al reloj de inicio
del ciclo. No se espera ni reintenta dentro del ciclo.

En el siguiente ciclo, si se dispone del resultado anterior local,
las solicitudes de ese grupo se omiten hasta la fecha guardada.
Deterministas y ensembles se tratan como dos endpoints diferentes;
no se presupone que tengan cuotas independientes a nivel de cuenta/IP.
La fuente omitida es UNKNOWN / QUOTA_BACKOFF, no un 429 nuevo ni voto
seco. Los campos acquisition.rate_limited y deferred son separados.
Se mantienen los resultados de otras fuentes y las reglas de combinación.

Alcance: solo pirineo_meta.run, y solo cuando previous está disponible.
No cancela solicitudes ya lanzadas en paralelo, no coordina otras
consultas Open-Meteo, no sincroniza distintos hosts, no persiste cuotas
entre runners efímeros y no demuestra mejora de tasa de éxito.
La sombra sigue sin modificar la salida operacional. La cadencia de
caché existente no cambia. Siguiente paso: ledger compartido de
peticiones y presupuestos por proveedor, respetando sus condiciones.
