# Adquisición Pirineo · 18/12/2026

Evidencia local: tres ensembles disponibles (12 puntos por modelo), cinco
deterministas con HTTP 429; cuatro fuentes de observación/aviso sin dos
credenciales y relieve fino parcial. No se conoce el intervalo de cuota
agotado ni la carga de otros clientes de la misma IP.

El campo histórico `status` conserva su significado de disponibilidad
de familias ensemble. `status_scope` lo hace explícito. `acquisition`
distingue disponibilidad ensemble, determinista y total; cuenta solicitudes
previstas y respuestas parseadas, no días completos ni habilidad. HTTP 429
conserva código y Retry-After si existe. No hay reintentos nuevos, ni cambio
de pesos, ni promoción de modelos. El caché existente es de 180 minutos.

Siguiente gate: medir coste efectivo de peticiones por endpoint, cadencia,
variables, puntos y horizonte, y registrar Retry-After; diseñar cooldown
persistente por endpoint e impedir ráfagas entre colectores. No inferir
causa exacta del 429 ni contratar cuota adicional antes de medirla.
