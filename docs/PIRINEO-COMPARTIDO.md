# Pirineo compartido · adquisición sin replicar secretos

Modo opcional, solo localhost. No cambia la vigilancia ni archivo Portinatx.

    python3 src/nowcast.py serve --port 8787 --pirineo-source shared --open

Orden de adquisición: Pages (donde Actions puede usar las credenciales
oficiales), Render, colector local. Cada paquete remoto incluye los cinco
JSON obligatorios; se rechaza si es incompleto, tiene más de seis horas,
está en el futuro más de seis minutos o falla el hash. Pages publica un
manifiesto de contenido después de los enriquecimientos; Render debe
proporcionar un identificador de generación con SHA-256 completo y
frescura. No se admiten generaciones antiguas de Render con hash parcial.
Los JSON remotos no se escriben en el archivo forense ni en el caché local.
Si fallan ambas fuentes se ejecuta el colector original; la interfaz
rechaza cambios de generación durante una lectura. Si no queda paquete
fresco, el servidor devuelve 503. Una vista ya abierta puede conservar la
última instantánea con su emisión original. Los informes oficiales y sus
edades siguen siendo independientes de la edad del paquete.

El modo local sigue siendo el predeterminado. El modo compartido no
traslada secretos, no publica archivos privados, no hace reintentos
inmediatos y no incluye espacio.json (enriquecimiento opcional no sellado)
ni parte de agente remoto. El parte local opcional permanece independiente.
No es una sincronización de archivos históricos ni un sistema de
notificaciones. Requiere que Pages haya desplegado el nuevo manifiesto
o que Render cumpla el contrato. No se acredita la vigencia de las claves
ni se garantiza que alguno de los servidores esté disponible.
