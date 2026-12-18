# Render gratuito · presión de memoria y prueba de aislamiento

Evidencia 18/12/2026 UTC: probe de origen 50323011804 a 15:08:39:
Pages 5/5, 8 modelos, 570 s de antigüedad; Render HTTP 503.
Los logs de la instancia gratuita muestran reinicios a 15:06:04,
15:07:55, 15:10:25, 15:12:42 y posteriormente. La métrica memory_usage
a 15:10 alcanza 536596480 B frente a memory_limit 536870900 B (512 MiB).
A 15:18 y 15:23 vuelve a acercarse al límite. CPU limitada a 0.15.
Compatible con presión de memoria y reinicios, no prueba concluyente
del motivo de terminación (sin mensaje OOM explícito).

Cambio: NOWCAST_SERIAL_COLLECTORS=1 en el perfil gratuito. Un único
worker selecciona el dominio con vencimiento más antiguo y ejecuta
su exportador completo, sin solapar los dos subprocess de adquisición.
Se mantiene el perfil paralelo por defecto y el mismo contenido,
frescura, API y validación. Un ciclo largo puede retrasar al otro
dominio; no se promete respetar la cadencia nominal bajo saturación.
No se recuperan todos los ciclos perdidos a la vez.

No modifica el servicio existente automáticamente ni contrata recursos.
Después de CI, aplicar la variable en Render y realizar un despliegue.
Verificar memoria, reinicios, los dos dominios y el probe independiente.
Si un solo exportador alcanza el límite, aislar su pico y evaluar una
estrategia ligera explícita; no presentar Pages replicado como adquisición
independiente. El plan gratuito sigue sin persistencia duradera.
