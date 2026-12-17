# MeteoPortinatx

[Español](README.md) · **English**

### Local meteorology. From the Mediterranean to the Pyrenees.

Weather behaves differently on opposite sides of a mountain and inside and outside a sheltered cove. A thunderstorm can pass close to Portinatx without bringing rain ashore yet transform sea conditions; in Cerdanya, a temperature inversion can separate rain from snow within a few hundred metres of elevation.

**MeteoPortinatx is an experimental, open-source weather observatory** combining observations, numerical forecasts and knowledge of the terrain to interpret these local differences. Its purpose is to turn scattered information into a useful picture of the situation without concealing uncertainty or mistaking a hypothesis for a measurement.

[**Open the observatory**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pyrenees](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decide](https://bionic0x.github.io/meteoportinatx/decidir/) · [Routes](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Decision support, not an official warning service. Official warnings take precedence. Unknown conditions do not mean absence of danger.

## The observatory

| Domain | What it helps investigate |
|---|---|
| **Portinatx and Ibiza** | Convection, rainfall, radar, wind, gust fronts, waves, buoys, sea level and currents. Regional observations are distinguished from conditions inside the cove. |
| **Eastern Pyrenees** | Cerdanya, Capcir, Andorra and an extension towards Haute-Ariège: atmospheric profiles, terrain, inversions, precipitation phase, snow, high-altitude wind, stations and ensembles. |

Both domains share modular acquisition, data contracts, traceability and an atmospheric core with terrain and unit checks. Territory-specific diagnostics retain their physical requirements. Full algorithm parity is not assumed: it is documented and tested. [Architecture](docs/ARQUITECTURA-UNIFICADA.en.md) · [Parity](docs/PARIDAD-ALGORITMOS.en.md) · [Zones](docs/ZONAS-MODULARES.en.md).

## From observation to decisions

**Observe.** Identify what was measured, where, when and with what coverage. A distant buoy or stale station reading does not necessarily represent local conditions.

**Interpret.** Compare deterministic models and ensembles against terrain, exposure and available observations. Distinguish forecast changes between model runs from demonstrated predictive skill.

**Decide.** The [Decide view](https://bionic0x.github.io/meteoportinatx/decidir/) organises evidence for five situations: a home beside a torrent, a boat or mooring, a second home, skiing and mountain activities, and meteorological analysis. It separates official warnings, observations and project diagnostics; it does not prescribe evacuation or navigation.

**Learn.** Preserve forecasts before an event occurs, then compare them with comparable observations. Gaps, exclusions and uncertainty are part of the evidence. Prospective calibration remains outstanding. [Protocol](docs/FORECAST-LEDGER-P0.en.md).

## Tools and research

| Tool | Scope |
|---|---|
| **Regional consoles** | Monitoring, atmosphere, surface, territory, models, ensembles, forensics and governance; marine conditions in Portinatx and snow/skiing in the Pyrenees. |
| **Snow and skiing** | Resort forecasts, snow levels, peaks, passes, access roads, indicative snowmaking windows and 17 ski areas in the engine. Resort and lift-pass reports are optional, depending on agent execution and published data. Official avalanche bulletins are linked or transcribed, not replaced. [Console (Spanish)](docs/PIRINEO-V2-CONSOLA.md) |
| **GPX planner** | Weather by route segment and estimated time, without uploading the track to a server. AROME HD 48-hour grid at 0.05°, in three-hour blocks: up to 176 cells, or 128 if the northern extension fails. Pages can reuse same-cycle ICON-EU as a fallback without splicing providers. [Contract and limits](docs/RUTAS-PIRINEO.en.md) |
| **Atmospheric profile** | Temperature, humidity, wind, hodographs, shear and pressure levels. Below-ground levels are excluded; experimental indices are not locally calibrated. |
| **Climate and terrain** | ERA5-Land 1991–2020 climatology for 34 points, rainfall percentile context, fine terrain and cold-pool diagnostics. Reanalysis is not a station measurement. [Sources](docs/CATALOGO-FUENTES.en.md) |
| **NWP archive** | Prospective capture of deterministic forecasts, ensembles and profiles; run identification, SHA-256 integrity and run-to-run drift and convergence analysis. [NWP-05](docs/NWP-CAPTURA.md) · [NWP-EVO](docs/NWP-EVOLUCION.md) (Spanish) |
| **SEPI and GEO** | Reproducible research into exceptional snow winters, persistence, atmospheric regimes, terrain and snow. No validated seasonal probabilities are issued. [SEPI](docs/SEPI.en.md) · [GEO](docs/SEPI-GEO-05.md) |
| **Zone packages** | Verifiable snapshots, installation and offline HTML reports. [Guide](docs/ZONAS-MODULARES.en.md) |

The new Pyrenees console is the primary entry point defined in the repository since 16 December 2026. The [classic console](https://bionic0x.github.io/meteoportinatx/pirineo/clasica/) remains available; the former `/pirineo/v2/` redirects to the main console. The ten-day ski report can be installed using `python3 src/pirineo_esqui.py instalar parte.json`; its agent is not part of automated deployment. English documentation is available, but full interface translation is not yet demonstrated.

## Operational status · 16 December 2026

| Layer | Status and evidence |
|---|---|
| Code | Application and API 0.6.0; engines 0.6.1. The development branch contains subsequent changes without a new declared release. |
| GitHub Pages | Snapshot publication, not streaming. The six-hour schedule is not guaranteed: between 10 November and 7 December, roughly two publications per day and gaps of up to 39.5 hours were observed. Check the issue time in each view. |
| Render Free | LIVE deployment confirmed through the Render API on 16 December at 20:23 CET, commit [8c65850](https://github.com/bionic0x/meteoportinatx/commit/8c6585018e248eebe6c1bcec9fe1981e1f0b8c00). It predates the latest main changes. End-to-end HTTP has not been reverified. |
| Availability | Render may sleep, return errors during startup and uses ephemeral storage. Autodeploy is disabled; the service has no configured health check despite the blueprint specifying one. |
| NWP-05 / EVO | Real captures began on 15 December, with a public archive in monthly Releases. Target cadence of two hours, with chained dispatch and cron fallback; continuity is unproven. Only OK cycles feed run-to-run comparison. |
| Scientific verification | Ledger, CRPS, episode-level metrics and persistence comparison are implemented; they do not establish out-of-sample calibration. Radar–gauge pair archiving is prepared, pending activation and instrumental evidence. |
| Private persistence | Durable storage and supervised acquisition still require installation or verification. Templates and workflows do not establish actual operation. |
| Quality | CI covers Python 3.10/3.11, JavaScript, browser tests, compilation and SHA-256 integrity. See [Actions](https://github.com/bionic0x/meteoportinatx/actions) for per-commit results. |

The public NWP archive preserves responses and derived data without overwriting; it is not a private data store. The optional read bridge via `METEO_BACKEND_URL` must fall back to a coherent snapshot set if the backend fails. Continuous monitoring and alert delivery are not guaranteed.

## Sources and confidence

The Pyrenean console integrates AEMET, Meteocat XEMA and Météo-France DPObs. A publication on 11 November 2026 included observations from all three networks and the French hourly archive; subsequent availability depends on providers, credentials and the freshness of each measurement. Pyrenean radar and satellite viewers are external: check their coverage and age. In RainViewer, the mosaic timestamp does not guarantee the timestamp of each radar.

[**ClimayNievePirineos**](https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm) is a private, unofficial network whose author permits data sharing with source attribution or a link to the station. The article does not establish a maximum frequency for automated requests. The connector currently retains a project-specific activation control: `permisos/cnp.json` or, only in a private local environment, `CNP_PERMISSION_VERIFIED=1`; this is not a prohibition stated in the article. [Conditions record](docs/CNP-PERMISO-20261111.en.md).

The manual describes the general table's intensity as the **daily maximum**, not the current intensity. The individual-page parser retains the field `intensidad_mmh`, whose meaning needs verification before it is treated as instantaneous. The 2014 manual also describes potential underestimation of rainfall and wind; these are indicative, station-dependent warnings, not universal correction factors.

## Phone sensors and haptics (experimental)

The `/dispositivo/` route offers optional vibration when the cycle signal rises or a diagnosis is lost, and displays browser-compatible sensors. A barometer, thermometer and hygrometer require an external native bridge that is not included. Measurements remain on the device and expire; enabling altitude requires geolocation permission. It works only while the page is open and visible: **it is not a push alert or continuous monitoring**. No vibration does not mean no danger. [Contract and limits](docs/DISPOSITIVO-SENSORES.en.md).

## Run locally

Requires Python 3.10 or later and its standard library. Some sources need optional credentials, which must be kept out of Git.

```bash
python3 src/nowcast.py selftest
python3 src/nowcast.py serve --port 8787 --portinatx-interval 300 --pirineo-interval 10800
```

Open [localhost:8787](http://localhost:8787/) and navigate to `/portinatx/`, `/pirineo/`, `/pirineo/clasica/` or `/decidir/`. The local server restricts refreshes to the same origin; the public API is read-only.

To work with zones and build the application:

```bash
python3 src/nowcast.py zone list
python3 src/nowcast.py zone plan portinatx
python3 src/nowcast.py zone plan pirineo
python3 src/nowcast.py zone fetch pirineo --output captura.zip
python3 src/nowcast.py zone inspect captura.zip
python3 src/nowcast.py zone report --pack captura.zip --output informe.html
python3 src/nowcast.py export
python3 scripts/build_site.py
python3 scripts/build.py
python3 scripts/integrity.py --check
```

You can also create profile templates, install packages and inspect evidence with `zone template`, `zone install` and `evidence`. [Commands and contracts](docs/ZONAS-MODULARES.en.md).

## Under the hood

| Component | Purpose |
|---|---|
| `src/portinatx_degen.py` | Coastal engine: radar, observations, warnings, marine data, models and private forensics. |
| `src/pirineo.py` and `src/pirineo_meta.py` | Mountain engine: terrain, profiles, snow and ensembles. |
| `src/atmospheric_core.py` | Shared atmospheric core; parity covers only the block tested with synthetic inputs. |
| `src/nowcast.py` and `src/nowcast_backend.py` | Orchestration, local server and read-only backend. |
| `src/public_fetch.js` | Consistent domain loading and static fallback. |
| `src/pirineo_app.html`, `src/pirineo_clasica.html` and `src/pirineo_esqui.py` | Pyrenees console with the Snow and skiing tab, and the previous console; contract, validation and installation of the ski report. |
| `src/route_engine.js` and `src/pirineo_ruta.html` | Private in-browser GPX route planner. |
| `scripts/build_site.py`, `scripts/build.py` and `scripts/integrity.py` | Website, portable application and SHA-256 integrity. |
| `scripts/nwp_capture.py` and `scripts/nwp_archivo_release.py` | Prospective forecast capture (NWP-05) with per-model cycle verification and a Releases archive that never overwrites. |
| `scripts/nwp_evolucion.py` | Run-to-run forecast evolution: drift, flip-flop and convergence by level, variable and point, with vector wind (experimental; [NWP-EVO](docs/NWP-EVOLUCION.md), Spanish). Analysis following valid captures via `nwp-evolucion.yml`. |
| `tests/` | Synthetic engine, interface and contract regressions. |

CI checks Python 3.10 and 3.11, JavaScript tests, integrity and the portable application build. Synthetic tests do not calibrate a forecast or guarantee external source availability.

The repository also configures seven [Codex agent divisions](docs/agency-agents.en.md): data, geospatial, backend, operations, quality, interface and security. These are profiles for compatible sessions; they do not create persistent agents or schedule work by themselves. Claude Code also has a project agent, `parte-esqui-pirineo` (`.claude/agents/`).

[Architecture](docs/ARQUITECTURA-UNIFICADA.en.md) · [Release notes](docs/RELEASE-NOTES.en.md) · [Assessment and roadmap](docs/EVALUACION-MODELO-USOS-POTENCIAL.en.md) · [Modular zones](docs/ZONAS-MODULARES.en.md) · [Algorithm parity](docs/PARIDAD-ALGORITMOS.en.md)
