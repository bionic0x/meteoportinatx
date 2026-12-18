# Prueba de orígenes compartidos · aceptación 0.7.0

`python3 src/nowcast_shared.py --strict` verifica Pages y Render de forma
independiente utilizando los mismos lectores que el Mac. Exige los cinco
archivos, su coherencia de generación, hash y antigüedad (máximo 6 h).
No llama a proveedores meteorológicos ni activa una adquisición local
explícita. Consultar Render puede despertar su instancia gratuita.
Si un origen no está disponible, queda UNKNOWN con categoría de error
y código HTTP cuando procede; no se vuelca el cuerpo ni la URL.

El workflow diagnóstico permite conservar el resultado sin secretos.
Su ejecución verde no significa que ambos orígenes hayan pasado:
la aceptación requiere leer el campo both_verified=true.
Las capturas pueden tener diferentes ciclos; no se exige identidad
entre Pages y Render. La disponibilidad de modelos en extended es
informativa y no equivale a cobertura temporal, calidad científica
ni garantía de operación futura. No se certifica el arranque en frío,
la persistencia del servicio gratuito ni el failover del Mac solo
porque este diagnóstico pase. Repetir tras despliegues y fallos reales.

No hay programación recurrente nueva. El uso normal de la app sigue
prefiriendo Pages y conserva el fallback Render/local.
