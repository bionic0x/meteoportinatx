# Decisión de credenciales — AEMET y rayos MTG-LI (#18/#23)

**Idioma / Language:** Español · [English](OPERATIVA-CREDENCIALES-20261111.en.md)

**Fecha: 11/11/2026.** La publicación Pages del commit `535c1e4`, ciclo `2026-11-11T15:43:48Z`, declara `aemet_cap=sin_clave`, `aemet_obs=sin_clave`, `rayos_mtg_li=sin_clave`. La presencia de fuentes internacionales como MeteoAlarm no reemplaza verificar el aviso primario AEMET; la UI debe identificar cuándo funciona solo como fallback.

**AEMET.** Obtener una API Key nueva mediante el procedimiento oficial, con vencimiento cada **tres meses** según los cambios anunciados por AEMET en julio–octubre de 2026. Guardarla exclusivamente en `Settings > Secrets and variables > Actions > AEMET_API_KEY`, nunca en variables públicas, commits, notas ni logs. Comprobar el resumen de presencia de `deploy.yml` y después `aemet_cap=ok` junto con tiempos/autoridad de la fuente, sin imprimir la clave. Registrar el vencimiento fuera de Git, en la variable de Actions `AEMET_KEY_EXPIRES` (`AAAA-MM-DD`, no secreta), y renovar con margen. El workflow diario `credential-expiry.yml` falla, y GitHub te avisa, si la clave caduca en 14 días o menos, ya caducó o está configurada sin fecha; solo comprueba que el secreto existe y nunca imprime su valor; cuando falle la API se publica explícitamente `sin_clave` o `error`, no un aviso AEMET inventado.

**EUMETSAT MTG-LI.** Decisión: **no configurar claves ni declarar cobertura eléctrica en vivo** hasta confirmar licencia y disponibilidad de producto Lightning Imager Level-2, credenciales (y su expiración), cuotas, latencia en producto, precisión espacial, qué se permite redistribuir y los indicadores de calidad. Pueden requerirse licencias adicionales para determinados datasets del Data Store. La familia eléctrica debe permanecer separada de lluvia y el estado `UNKNOWN`/sin cobertura no puede rebajarse a «sin rayos». Permiso concreto y validación con rayos conocidos → nueva PR controlada; sin ellos, mantenerlo fuera del alcance operativo público.

En GitHub: [secretos Actions](https://github.com/bionic0x/meteoportinatx/settings/secrets/actions). Documentación de origen: [novedades AEMET](https://opendata.aemet.es/centrodedescargas/novedades), [EUMETSAT Data Store](https://user.eumetsat.int/resources/user-guides/frequently-asked-questions-for-data-store). **Verificación posterior de AEMET (11/11/2026):** se ha constatado la disponibilidad del secreto durante el intento 2 del workflow [#43058201677](https://github.com/bionic0x/meteoportinatx/actions/runs/43058201677). El artefacto de esa ejecución (id 13873307318; instantánea `2026-11-11T16:34:50Z`) indica `aemet_cap=ok` (515 mensajes CAP, 12 en zona 645301), `aemet_obs=ok` (2 estaciones) y `fuente_oficial=AEMET_CAP+METEOALARM`. Esta evidencia demuestra adquisición y procesamiento, no demuestra todavía la publicación pública: ese intento falló durante `deploy-pages` por dos artefactos llamados `github-pages` en el mismo run. El workflow se modifica para distinguir artefactos por `github.run_attempt`; la publicación deberá comprobarse mediante un nuevo run completo. No se han expuesto valores de secretos ni instalado claves en Render.

**Météo-France (API DPObs, tiempo real).** Clave gratuita de portail-api.meteofrance.fr guardada como secreto de Actions `METEOFRANCE_API_KEY` (conector `src/meteo_france_obs.py`, enviada mediante la cabecera `apikey`). `deploy.yml` la pasa al ciclo e informa solo de su presencia. Si al generarla elegiste una caducidad, regístrala en la variable `METEOFRANCE_KEY_EXPIRES` (`AAAA-MM-DD`) y `credential-expiry.yml` avisará 14 días antes; sin fecha, solo informa. El workflow `meteofrance-probe.yml` comprueba la clave sin imprimirla e indica el código HTTP: 401 = token caducado o inválido; 403 = aplicación sin suscripción a la API «Données d'observation» o credencial de otro tipo. Datos bajo Licence Ouverte: se publican citando a Météo-France y la hora del último dato.


## Revisión del 30-11-2026: avisos de «Credential expiry»

**OBSERVADO** en el historial de Actions:
- Los **únicos fallos** son dos ejecuciones manuales del **11-11-2026**:
  - la primera, porque la clave de AEMET no tenía fecha registrada;
  - la segunda, porque la fecha estaba en formato ISO con hora.

  Las dos se corrigieron ese día: el script acepta ese formato y la variable está definida.
- Desde entonces, **todas las ejecuciones diarias terminan en verde**. Clave de AEMET vigente hasta el 02-02-2027.
- El aviso que quedaba era que la clave de Météo-France estaba «presente sin fecha registrada».
  - **Resuelto en código:** si la clave es un JWT, se lee solo su campo `exp`. Ni la clave ni el resto del token se
    imprimen.
  - Si la clave de AEMET también es un JWT y su `exp` no coincide con `AEMET_KEY_EXPIRES`, se avisa.
- La ejecución programada a las 06:17 UTC arranca entre las 14 y las 18 UTC por la cola de GitHub. Es un retraso
  inocuo para un aviso con 14 días de margen.
- El aviso `DEP0040 punycode` de los registros viene de las acciones de Node de GitHub, no de este repositorio.
