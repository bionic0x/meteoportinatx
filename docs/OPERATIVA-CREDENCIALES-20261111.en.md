# Credential decision — AEMET and MTG-LI lightning (#18/#23)

**Language / Idioma:** [Español](OPERATIVA-CREDENCIALES-20261111.md) · English

**Date: 2026-11-11.** The Pages publication of commit `535c1e4`, cycle `2026-11-11T15:43:48Z`, reports `aemet_cap=sin_clave`, `aemet_obs=sin_clave`, `rayos_mtg_li=sin_clave` (no key). The presence of international sources such as MeteoAlarm does not replace verification of the primary AEMET warning; the UI must identify when it is working only as a fallback.

**AEMET.** Obtain a new API key through the official process, expiring every **three months** under changes announced by AEMET in July–October 2026. Store it only in `Settings > Secrets and variables > Actions > AEMET_API_KEY`, never in public variables, commits, notes or logs. Check the presence summary in `deploy.yml`, then check for `aemet_cap=ok` and the source times and authority, without printing the key. Record expiry outside Git in the Actions variable `AEMET_KEY_EXPIRES` (`YYYY-MM-DD`, not secret), and renew in advance. The daily `credential-expiry.yml` workflow fails, and GitHub notifies you, if the key expires in 14 days or less, has already expired, or is configured without a date; it checks only whether the secret exists and never prints its value. When the API fails, `sin_clave` or `error` is published explicitly, rather than an invented AEMET warning.

**EUMETSAT MTG-LI.** Decision: **do not configure keys or claim live lightning coverage** until the licence and availability of the Lightning Imager Level-2 product, credentials (and their expiry), quotas, product latency, spatial accuracy, redistribution permissions and quality indicators have been confirmed. Additional licences may be required for some Data Store datasets. Lightning must remain separate from rainfall, and `UNKNOWN`/no coverage must not be downgraded to “no lightning”. Specific permission and validation against known lightning events → a new controlled PR; without these, keep it outside the public operational scope.

On GitHub: [Actions secrets](https://github.com/bionic0x/meteoportinatx/settings/secrets/actions). Source documentation: [AEMET news](https://opendata.aemet.es/centrodedescargas/novedades), [EUMETSAT Data Store](https://user.eumetsat.int/resources/user-guides/frequently-asked-questions-for-data-store). **Subsequent AEMET verification (2026-11-11):** the secret was confirmed available during attempt 2 of workflow [#43058201677](https://github.com/bionic0x/meteoportinatx/actions/runs/43058201677). That run's artifact (ID 13873307318; snapshot `2026-11-11T16:34:50Z`) reports `aemet_cap=ok` (515 CAP messages, 12 in area 645301), `aemet_obs=ok` (2 stations), and `fuente_oficial=AEMET_CAP+METEOALARM`. This evidence demonstrates acquisition and processing, but does not yet demonstrate public deployment: that attempt failed during `deploy-pages` because two artifacts in the same run were named `github-pages`. The workflow is being changed to distinguish artifacts by `github.run_attempt`; deployment must be checked with a new complete run. No secret values were exposed and no keys were installed in Render.

**Météo-France (DPObs API, real time).** A free key from portail-api.meteofrance.fr is stored as the Actions secret `METEOFRANCE_API_KEY` (connector `src/meteo_france_obs.py`, sent in the `apikey` header). `deploy.yml` passes it to the cycle and reports only its presence. If an expiry date was chosen at creation, record it in `METEOFRANCE_KEY_EXPIRES` (`YYYY-MM-DD`), and `credential-expiry.yml` will warn 14 days beforehand; without a date it only reports. The `meteofrance-probe.yml` workflow checks the key without printing it and reports the HTTP code: 401 = expired or invalid token; 403 = application not subscribed to the “Données d'observation” API or a different credential type. Data are under Licence Ouverte: publication credits Météo-France and shows the time of the latest datum.


## Review of 30-11-2026: "Credential expiry" notices

**OBSERVED** in the Actions history:
- The **only failures** are two manual runs on **11-11-2026**:
  - the first because the AEMET key had no registered date;
  - the second because the date was in ISO format with a time.

  Both were fixed that day: the script accepts that format and the variable is set.
- Since then, **every daily run has passed**. The AEMET key is valid until 02-02-2027.
- The remaining notice was the Météo-France key being "present without a registered date".
  - **Fixed in code:** if the key is a JWT, only its `exp` claim is read. Neither the key nor the rest of the
    token is printed.
  - If the AEMET key is also a JWT and its `exp` differs from `AEMET_KEY_EXPIRES`, a notice is issued.
- The run scheduled for 06:17 UTC starts between 14:00 and 18:00 UTC because of GitHub's queue. The delay is
  harmless for a notice with a 14-day margin.
- The `DEP0040 punycode` warning in the logs comes from GitHub's Node actions, not from this repository.
