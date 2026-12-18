# NEXUS · medición de peticiones por hora real

Amplía el contador existente #256. Se conservan las anotaciones históricas
por host; se emite además una anotación por hora UTC real observada, basada
en los eventos urllib.Request. El informe distingue la aproximación por hora
de inicio del job de los nuevos datos medidos. No suma ambos conjuntos.
Los contadores son intentos, no unidades de cuota facturables, respuestas
HTTP, llamadas lógicas, ni utilización total del proveedor.

ALP RC3 privado se incorpora como sexto workflow medido, con lista cerrada
de hosts Open-Meteo; se omiten Drive, credenciales, rutas, parámetros y
contenidos. No cambia la cadencia ni los permisos del workflow. Las
anotaciones son agregadas; no se publica el registro bruto.

`python3 scripts/request_audit.py report --days 7 --host api.open-meteo.com`
requiere gh autenticado. El bloque observed_utc_hour indica cuántos jobs
tienen anotaciones horarias y su máximo observado. Las horas sin medición
no se consideran cero real. El informe sigue limitado a procesos Python
instrumentados; no incluye Mac, Render, Node, otros clientes, procesos
interrumpidos antes de atexit ni llamadas de runners no instrumentados.
Las consultas históricas de jobs/anotaciones tienen paginación limitada;
no se certifica cobertura completa. La ventana se evalúa por horas enteras.

No fija presupuestos, no bloquea solicitudes y no acredita que el límite
de un proveedor sea por host. Primero medir durante siete días con cobertura
documentada, después diseñar una política de reparto con límites revisados.
