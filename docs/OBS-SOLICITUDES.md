# OBS-03: solicitudes a operadores y verificación de la atribución de CYNP

**Fecha:** 30-11-2026. Los envíos los hace **el titular**: nada se ha enviado desde aquí. Las plantillas no
incluyen datos personales ni credenciales.

## 1. Atribución de Clima y Nieve Pirineos en la web publicada (verificada)

**OBSERVADO** el 30-11-2026 a las 14:55 UTC, con un navegador sin sesión en
`https://bionic0x.github.io/meteoportinatx/pirineo/`:
- pestaña **«Superficie»**, lista de fuentes: «Datos: Datos de estaciones: Clima y Nieve Pirineos
  (www.climaynievepirineos.com), red de M. Lobera, citados con permiso». Es visible.
- estado de la fuente: «cnp · ok · 4 estaciones (1 sin dato en 24 h, no se muestran)».
- también figura en el texto de fuentes de la cabecera de observaciones («ClimayNievePirineos (Envalira, Bordes,
  El Tarter, Incles)») y en `pirineo/api/core.json` (`atribuciones`).

Evidencia: `docs/datos/obs-net/cynp-atribucion-20261130.png`.

**Hallazgos menores (P2, propuestos, sin tocar la web):**
- La atribución solo aparece en «Superficie». No está en la pestaña inicial «Situación».
- El estado usa el código interno `cnp`, que es jerga cruda. Debería decir «Clima y Nieve Pirineos».
- «ClimayNievePirineos» sin espacios en el texto de cabecera, frente a «Clima y Nieve Pirineos» en la atribución.

## 2. Solicitud a Clima y Nieve Pirineos (ampliación)

> **Asunto:** MeteoPortinatx · ampliación de datos de vuestras estaciones (humedad, históricos y metadatos)
>
> Hola:
>
> Gracias de nuevo por permitirnos usar y citar los datos de vuestra red. Ya aparecen en la web con la cita
> «Clima y Nieve Pirineos (www.climaynievepirineos.com)».
>
> Para usarlos mejor en la estimación de la cota de nieve y de las ventanas de producción de nieve, os pediríamos,
> si os parece bien:
> 1. **Humedad relativa** (y punto de rocío, si lo tenéis) de cada estación. Una opción es compartir las
>    estaciones en WeatherLink con una clave de solo lectura; otra, una exportación periódica.
> 2. **Históricos** horarios o diezminutales de T, HR, presión, viento y lluvia, de las temporadas disponibles.
> 3. **Coordenadas exactas** (±50 m) y altitud de cada estación, sobre todo de las del Pirineo aragonés,
>    Benasque, Tena y Arán.
> 4. **Metadatos:** modelo (Vantage Pro2 o Vue), pantalla pasiva o aspirada, altura de los sensores, pluviómetro
>    calefactado o no, zona horaria del registrador, fecha de instalación y cambios, y una foto del entorno.
> 5. Si queréis cambiar la **forma de citaros** o el **intervalo de consulta** (ahora, como mínimo 30 min).
>
> Nos comprometemos a seguir citando la fuente y a no redistribuir los datos brutos. Podéis revocar el permiso en
> cualquier momento. Cada variable pasa un control de calidad propio antes de usarse para algo cuantitativo.
>
> Un saludo,
> Javier — MeteoPortinatx (proyecto experimental, no oficial)

## 3. Solicitud a MeteoCadí

> **Asumpte / Asunto:** Permís per citar i fer servir dades de les vostres estacions · MeteoPortinatx
>
> Hola:
>
> Som un projecte experimental i no oficial de diagnòstic meteorològic del Pirineu oriental (MeteoPortinatx). Ens
> agradaria fer servir les dades de les vostres estacions de la Cerdanya i l'Alt Urgell, **citant-vos sempre** i
> només si ens hi autoritzeu. Us demanaríem:
> 1. **Permís** d'ús, amb l'àmbit (només intern o també a la web pública), la forma de cita, l'interval mínim de
>    consulta i, si escau, la data de fi.
> 2. **Llicència** o condicions de les dades.
> 3. **Coordenades exactes**, altitud i metadades de cada estació (model, pantalla, alçada dels sensors,
>    pluviòmetre, zona horària).
> 4. Si és possible, **humitat relativa** i **històrics**.
>
> Fins que ens respongueu, les vostres estacions no es fan servir per a res.
>
> Moltes gràcies,
> Javier — MeteoPortinatx

## 4. Registro de permisos

Cuando un operador responda:
- la prueba de la autorización se guarda en el **almacén privado** (no en el repositorio);
- en `permisos/<fuente>.json` se registran solo el rol del autorizante, las fechas, el ámbito, la atribución, el
  intervalo y una referencia, con el formato de `permisos/cnp.example.json`;
- las credenciales de WeatherLink van como `WEATHERLINK_API_KEY` y `WEATHERLINK_API_SECRET` en el entorno o en
  los secretos de GitHub, nunca en el repositorio ni en el chat.

**Bloqueos externos:** ambas solicitudes dependen de la respuesta de los operadores. Hasta entonces, los
conectores Davis están inactivos y las clases son las iniciales del protocolo (CYNP: T B2, lluvia B1, viento B1;
MeteoCadí: B0).
