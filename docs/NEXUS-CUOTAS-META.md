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


## Segunda puerta: 429 dentro del mismo ciclo

19/12/2026. El primer desglose de Pages (#328, job 155742521474)
contabilizó 66 intentos NWP: Portinatx 17, Pirineo 22, V2 10,
zonas 17. El probe de 09:59 UTC mostró 3/8 modelos extendidos
en ambos orígenes, sin establecer la causa. No son unidades
facturables ni prueba de peticiones idénticas.

Cada ámbito operacional adquiere secuencialmente sus modelos.
Los dos ámbitos pueden ejecutarse en paralelo (máximo dos workers,
o uno en el perfil gratuito). Después del primer 429, las nuevas
consultas del mismo ámbito se marcan QUOTA_BACKOFF hasta su plazo.
Se calcula Retry-After desde la recepción del error, no desde el
inicio del ciclo; el reloj inyectado de las pruebas sigue fijo.
No se duerme ni reintenta; Retry-After=0 no impone espera adicional.
La sombra va después y no puede prolongar el backoff operacional.
Si el 429 llega en la primera consulta determinista, se hacen
1 y no 5 intentos deterministas, con 4 diferidos explícitos.
No se modifica la lista de modelos ni se reemplazan por valores
antiguos o cero. Un 429 puede tener alcance mayor o menor que el
endpoint; la política por grupo es conservadora y podría diferir
un modelo que sí habría respondido. La latencia puede aumentar.
No sincroniza runners, no mide cuotas reales de cuenta/IP y no
certifica recuperación de cobertura. Requiere CI y prueba real.
