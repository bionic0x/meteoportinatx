# Registro de permisos — ClimayNievePirineos (#9)

**Idioma / Language:** Español · [English](CNP-PERMISO-20261111.en.md)

**Estado al 11/11/2026: difusión de datos con atribución expresamente permitida por el proveedor; acceso automatizado y su cadencia no especificados.** La página [Modo de utilización y características de las estaciones](https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm), consultada el 11/11/2026, indica al final que los datos pueden utilizarse en medios, webs, foros y blogs, citando la fuente o enlazando la estación concreta. La página también describe su red como privada. No concreta endpoints, frecuencia de extracción automatizada, retención histórica ni condiciones comerciales. El gate de acceso automatizado se mantiene por prudencia mientras se aclaran esos extremos; esto no debe presentarse como prohibición expresa del proveedor. El foro y las imágenes quedan fuera de esta evidencia.

## Estado de las evidencias

| Campo | Estado |
|---|---|
| Origen y responsable identificados en el artículo | Marco Lobera / ClimayNievePirineos; vigencia del contacto por verificar |
| Lectura programática de tablas de estaciones | NO ESPECIFICADA en el artículo |
| Límites de frecuencia, horarios y caché automatizada | NO ESPECIFICADOS; actualización de tablas cada 10 min no equivale a límite de extracción |
| Difusión de datos en webs y otros medios | PERMITIDA con cita de la fuente o enlace a la estación; detalles de series históricas y conservación no especificados |
| Coordenadas y metadatos instrumentales confirmados por estación | PENDIENTE |
| Permiso para imágenes, comentarios o textos de foros | NO; fuera de alcance |
| Evidencia pública | Artículo del proveedor consultado el 11/11/2026; revocación y condiciones automatizadas no especificadas |

## Consulta pendiente al administrador
Asunto: Solicitud de autorización para uso no comercial de datos de estaciones en MeteoPortinatx

> Estamos desarrollando MeteoPortinatx, herramienta experimental y gratuita para Cerdanya, Capcir y Andorra. Hemos visto que autorizáis difundir datos con atribución. Querríamos aclarar las condiciones para consultar mediante un proceso automatizado las tablas de estaciones de ClimayNievePirineos. No solicitamos acceder al foro privado ni copiar fotografías, mensajes o datos personales. ¿Se autoriza la consulta, bajo qué límite de frecuencia, a qué URLs y estaciones, con qué atribución y política de conservación/republicación? ¿Se permiten métricas agregadas y comparativas? ¿Existe un feed o API preferido? Agradeceríamos también saber cómo revocar el permiso y la fuente de coordenadas/metadatos de cada sensor.

No enviar a direcciones inferidas de terceros. Registrar respuesta con fecha UTC, emisor/rol y medio de verificación en un expediente **privado**; incorporar solo la constancia de autorización y sus términos al repositorio público, sin datos personales del contacto ni capturas privadas. Revisar `robots.txt` y políticas, además de la autorización; ninguno sustituye al otro.

## Gate para habilitar acceso automatizado
- Registrar la evidencia pública de difusión con atribución y aclarar las condiciones aplicables al acceso automatizado, endpoints, frecuencia y fines del proyecto.
- Tasa de peticiones, `User-Agent` identificativo, `If-Modified-Since`/caché, límites de retención y mecanismo de revocación acordados.
- Coordenadas y metadatos del sensor contrastados; pruebas de zona horaria/DST, edad instrumental, duplicados y detección de observación sospechosa.
- Los testimonios comunitarios siguen `UNVERIFIED` con peso cero en alertas y sin copiar nombres, fotos, textos de foro.
- Protocolo de retirada: desactivar variable, detener peticiones, revocar credenciales y eliminar copias conforme al permiso.

**Estado operativo:** el test `tests/test_community_permission.py` ya verifica que, sin permiso, no se accede a la red. No se ha enviado ninguna solicitud de autorización desde esta sesión. #9 permanece abierta.

## Activación automática al documentar las condiciones necesarias

El permiso ya no depende de una variable: es el fichero `permisos/cnp.json` (plantilla y campos en `permisos/README.md`). Basta con subirlo a `main` con los términos reales:
- **Periodo:** se activa el día `valido_desde` y se desactiva sola tras `valido_hasta`. Admite permisos por un periodo determinado o indefinidos (`null`).
- **Ámbito:** `ambito` decide si cubre solo el uso privado/local o también Pages y Render (`METEO_PUBLIC_BUILD=1`). Con ámbito solo privado, la web pública nunca lo usa.
- **Atribución:** se muestra siempre que se usan los datos.
- **Cadencia:** `intervalo_min_minutos` fija el tiempo mínimo entre consultas.
- **Aviso:** el workflow diario `credential-expiry.yml` avisa 14 días antes del vencimiento.
- **Revocación:** borrar el fichero o adelantar `valido_hasta`.

Actualización de hardening 0.7.0 (propuesta 20/12/2026): `CNP_PERMISSION_VERIFIED=1` deja de habilitar el adaptador incluso en privado. Se requiere registro vigente; borrar el fichero revoca también el acceso local. No cambia la autorización documentada del 30/11.

## Activación del 30-11-2026

- **Estado:** el titular confirma que Clima y Nieve Pirineos permite el uso de los datos **siempre que se cite la
  fuente**, en línea con las condiciones publicadas en la página de la red. Se sube `permisos/cnp.json`:
  - ámbito privado y público;
  - sin fecha de fin;
  - cadencia mínima de 30 minutos (las tablas se refrescan cada 10);
  - atribución con la web de la red.
- **Efecto:** el conector `src_cnp` vuelve a consultar las 4 estaciones de Andorra (Port d'Envalira, Bordes
  d'Envalira, El Tarter e Incles). La atribución aparece siempre que se muestran sus datos.
- **Sin cambios en el uso de los datos:**
  - siguen siendo observaciones de una red privada;
  - no se convierten en aviso;
  - la verificación las trata como clase B, con `qc=UNKNOWN` hasta que el titular declare un criterio de calidad
    (protocolo multimodelo §6.8);
  - las limitaciones instrumentales (lluvia corta, viento bajo, intensidad máxima diaria) siguen en la interfaz.
- **Sigue pendiente con la red** (no se corrige automáticamente):
  - coordenadas y metadatos de cada sensor;
  - Port d'Envalira: 2.380 m en el directorio frente a 2.408 m en la propia tabla de la estación (la discrepancia
    está dentro de la red);
  - El Tarter: el directorio usa `eltarternordic`, pero la tabla `tarter` responde;
  - **comprobación del 30-11-2026, 09:45 UTC** (una lectura por estación): 4 de 4 tablas leídas. **Incles lleva
    sin actualizar desde el 21-11-2026**. Como pasa de 24 h, el motor **no la muestra**; desde OBS-NET-02, el
    estado de la fuente lo indica («1 sin dato en 24 h, no se muestran»);
  - acceso a los históricos.
- **Revocación:** borrar `permisos/cnp.json`, o fijar `valido_hasta`, y subirlo a `main`.

## Política de retención y eliminación (#9) — PROPUESTA, pendiente de aceptación del dueño

Estado: **propuesta escrita**. No sustituye la aclaración del proveedor sobre conservación y republicación (sigue `NO ESPECIFICADA`) y no activa ningún acceso. El dueño de la decisión puede aceptarla, cambiarla o rechazarla.

| Aspecto | Propuesta |
|---|---|
| Qué se conserva | Solo valores de estación (variable, valor, unidad, hora instrumental UTC, identificador de estación) y la atribución. Nada de foro, nombres, fotos, textos ni datos personales |
| Para qué | Mostrar el dato actual con su edad y, si el proveedor lo acepta, contrastes agregados; nunca republicar la serie como propia ni entrenar con ella |
| Plazo | Dato mostrado: el de la última lectura, con su edad. Serie conservada: máximo 30 días hasta que el proveedor acepte otra cosa por escrito |
| Revocación | Si el proveedor lo pide o cambia sus condiciones: se apaga el acceso automatizado (`permisos/cnp.json`), se borra la serie conservada y se anota la fecha UTC en el expediente privado |
| Eliminación | Borrado de la serie y de las cachés derivadas; la huella estable de un reporte comunitario (`UNVERIFIED`) se elimina con ella |
| Metadatos del sensor | Coordenadas y metadatos siguen `PENDIENTE` hasta que el proveedor los confirme; sin ellos las estaciones no entran en gates ni en alertas |
| Peso en el modelo | Testimonios comunitarios: `UNVERIFIED`, peso 0, sin aviso oficial, sin entrenamiento |
| Corroboración independiente | Pendiente: ninguna observación de esta red se usa como única base de una conclusión |

Sin cumplir (humano/externo): respuesta del proveedor a la consulta de arriba y decisión del dueño sobre si el permiso del 30/11 basta.
