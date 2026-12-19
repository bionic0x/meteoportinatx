# Render · segundo aislamiento de memoria (19/12/2026)

La serialización exterior #315 no acredita estabilidad. Tras el
despliegue de 18/12 21:38 UTC, logs muestran reinicios a 21:43,
21:47, 21:50, 21:53, 21:56 y posteriores. Hubo otros despliegues.
En el despliegue LIVE 5220122 de 22:30 UTC, memory_usage a 22:35
fue 533331970 B (508.6 MiB, 99.34% de 536870900 B); nuevos
reinicios a 22:35, 22:37, 22:40, 22:44. Las métricas son muestras,
no máximos instantáneos. No hay prueba explícita OOM ni atribución
causal a un único dominio.

Hallazgo de código: pirineo_meta.run lanza ocho tareas simultáneas,
y cada Future ensemble retenía las matrices horarias completas
hasta salir de la colección. Solo se necesitaba número de ubicaciones
y resumen diario (los metadatos de sombra se extraen antes).
La solución devuelve solo esos datos, libera el diccionario raw
tras parseo y retira cada Future del registro al consumirlo.
PIRINEO_META_WORKERS=1 limita la concurrencia de metaanálisis en
el blueprint gratuito. Default 8 sin alterar Mac/Pages. No se
eliminan modelos, estaciones, miembros, días ni umbrales.
Los deterministas conservan únicamente su resultado diario.
Se conserva semántica 429, cobertura y sombra.

Pruebas: mismo resultado sintético con 1 y 8 workers; validación
de límites de configuración. No es benchmark de RSS. El beneficio
real, duración y posible retraso de Portinatx deben comprobarse en
Render después de CI y de aplicar la variable efectiva. Si persiste
el fallo, aislar picos por dominio y considerar perfil de réplica
explícita de Pages, sin denominarlo adquisición independiente.
No se cambia el plan gratuito ni se activa nueva configuración real.
