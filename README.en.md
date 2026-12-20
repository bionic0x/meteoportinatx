# MeteoPortinatx

[Español](README.md) · **English**

### Local meteorology. From the Mediterranean to the Pyrenees.

Weather behaves differently on opposite sides of a mountain and inside and outside a sheltered cove. A thunderstorm can pass close to Portinatx without bringing rain ashore yet transform sea conditions; in Cerdanya, a temperature inversion can separate rain from snow within a few hundred metres of elevation.

**MeteoPortinatx is an open-source regional weather observatory and research laboratory.** It combines observations, numerical forecasts, physical geography and verification tools to understand weather at local scales. From Ibiza's coast to the ski areas of the Pyrenees, its purpose is to turn scattered data into evidence for decisions, then test what the forecasts got right.

[**Open the observatory**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pyrenees](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decide](https://bionic0x.github.io/meteoportinatx/decidir/) · [Routes](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Decision support, not an official warning service. Official warnings take precedence. Unknown conditions do not mean absence of danger.

## Project status · 20 December 2026

**Latest verified published version: [v0.7.1](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.1).** The 0.7.2 software candidate is prepared on `main` ([#651](https://github.com/bionic0x/meteoportinatx/pull/651)), pending its exact tag and acceptance. Technical acceptance of a SHA does not establish predictive skill or continuous availability.

| Track | Status and evidence |
|---|---|
| Public observatory | Snapshot-based service; check source, time and freshness before use. |
| 0.7.2 · ALP | Candidate metadata merged. `TAG_AND_ACCEPTANCE_REQUIRED`; no new publication verified. |
| 0.7.3 · NEXUS | [#658](https://github.com/bionic0x/meteoportinatx/pull/658) open, integration after 0.7.2; no provider activation or weight changes. |
| 0.8.0 · GEO-OBS / H11 | [Experimental branch](https://github.com/bionic0x/meteoportinatx/tree/release/0.8.0-dev) and [gate #501](https://github.com/bionic0x/meteoportinatx/issues/501). Isolated research; not a release or deployment authorization. |
| Satellite | MTG LI [#652](https://github.com/bionic0x/meteoportinatx/pull/652) and FCI [#654](https://github.com/bionic0x/meteoportinatx/pull/654) open; NASA VIIRS verifier [#669](https://github.com/bionic0x/meteoportinatx/pull/669) merged into main. No demonstrated operational coverage. |
| Acceptance | [#500](https://github.com/bionic0x/meteoportinatx/issues/500): technical GO for the certified historical SHA; **operational/predictive NO GO**, `operational_release_ready=false`. |

[The observatory](#the-observatory) · [Tools](#tools-and-research) · [Scientific results](#scientific-laboratory--reproducible-evidence) · [Operational status](#operational-status--20-december-2026) · [Roadmap](#priorities-and-acceptance-gates) · [Installation](#run-locally)

**Release metadata:** [generated STATUS.md](STATUS.md) · [dated operational evidence and maturity](OPERATIONS.en.md) · [scientific evidence index](SCIENCE.en.md). The summary above is a dated editorial snapshot, not an automatic live status.

## The observatory

| Domain | What it helps investigate |
|---|---|
| **Portinatx and Ibiza** | Convection, rainfall, radar, wind, gust fronts, waves, buoys, sea level and currents. Regional observations are distinguished from conditions inside the cove. |
| **Eastern Pyrenees** | Cerdanya, Capcir, Andorra and Haute-Ariège: atmospheric profiles, terrain, inversions, precipitation phase, snow, high-altitude wind and ensembles. SEPI's scientific reference domain. |
| **Central Pyrenees** | Val d'Aran and Alta Ribagorza (Benasque), active comparison domains in the code. Tena and Jacetania remain prepared but inactive. |

The domains share modular acquisition, data contracts, traceability and an atmospheric core with terrain and unit checks. Territory-specific diagnostics retain their physical requirements. Full algorithm parity is not assumed: it is documented and tested. [Architecture](docs/ARQUITECTURA-UNIFICADA.en.md) · [Parity](docs/PARIDAD-ALGORITMOS.en.md) · [Zones](docs/ZONAS-MODULARES.en.md).

## From observation to decisions

**Observe.** Identify what was measured, where, when and with what coverage. A distant buoy or stale station reading does not necessarily represent local conditions.

**Interpret.** Compare deterministic models and ensembles against terrain, exposure and available observations. Distinguish forecast changes between model runs from demonstrated predictive skill.

**Decide.** The [Decide view](https://bionic0x.github.io/meteoportinatx/decidir/) organises evidence for five situations: a home beside a torrent, a boat or mooring, a second home, skiing and mountain activities, and meteorological analysis. It separates official warnings, observations and project diagnostics; it does not prescribe evacuation or navigation.

**Learn.** Preserve forecasts before an event occurs, then compare them with comparable observations. Gaps, exclusions and uncertainty are part of the evidence. Prospective calibration remains outstanding. [Protocol](docs/FORECAST-LEDGER-P0.en.md).

### METEOREGIONAL method

- Separate synoptic forcing, mesoscale ingredients, risk geometry, impact probability and conditional severity.
- Compare deterministic forecasts, ensembles and observations according to scale, lead time and availability; distinguish member fractions from calibrated probabilities.
- Prioritize radar, satellite, lightning and stations as the event approaches; missing coverage does not mean absence of a phenomenon.
- At the coast, separate rain, lightning, convective gusts and sea conditions. In mountains, resolve terrain, inversions, windward/leeward effects, precipitation phase and wet-bulb temperature; do not impose a universal lapse rate or fixed snow-to-liquid ratio.
- Record cycle, UTC valid time, units, provenance, coverage, QC and reasons for abstention; show local time with correct seasonal offsets. Preserve evidence for and against each hypothesis.

This is the project's methodological framework, not a claim that every diagnostic is implemented, available or validated.

## Tools and research

| Tool | Scope |
|---|---|
| **Regional consoles** | Monitoring, atmosphere, surface, territory, models, ensembles, forensics and governance; marine conditions in Portinatx and snow/skiing in the Pyrenees. |
| **Snow and skiing** | Resort forecasts, snow levels, peaks, passes, access roads, indicative snowmaking windows. Six central-Pyrenean resorts have been added to the eastern terrain inventory: Baqueira, Cerler, Boí Taüll, Espot, Port Ainé and Tavascan. Resort and lift-pass reports are optional, depending on agent execution and published data. Official avalanche bulletins are linked or transcribed, not replaced. [Console (Spanish)](docs/PIRINEO-V2-CONSOLA.md) |
| **GPX planner** | Weather by route segment and estimated time, without uploading the track to a server. AROME HD 48-hour grid at 0.05°, in three-hour blocks: up to 176 cells, or 128 if the northern extension fails. Pages can reuse same-cycle ICON-EU as a fallback without splicing providers. [Contract and limits](docs/RUTAS-PIRINEO.en.md) |
| **Atmospheric profile** | Temperature, humidity, wind, hodographs, shear and pressure levels. Below-ground levels are excluded; experimental indices are not locally calibrated. |
| **Climate and terrain** | ERA5-Land 1991–2020 climatology for 34 points, rainfall percentile context, fine terrain and cold-pool diagnostics. Reanalysis is not a station measurement. [Sources](docs/CATALOGO-FUENTES.en.md) |
| **NWP archive** | Prospective capture of deterministic forecasts, ensembles and profiles; run identification, SHA-256 integrity and run-to-run drift and convergence analysis. [NWP-05](docs/NWP-CAPTURA.md) · [NWP-EVO](docs/NWP-EVOLUCION.md) (Spanish) |
| **SEPI and GEO** | Reproducible research into exceptional snow winters, persistence, atmospheric regimes, terrain and snow. No validated seasonal probabilities are issued. [SEPI](docs/SEPI.en.md) · [GEO](docs/SEPI-GEO-05.md) |
| **ALP Intelligence** | Ski operations laboratory and Alp 2500 digital twin: piste/lift topology, exposure, microclimate, profile forecasts, snowmaking, connectivity, economic scenarios and snowpack simulation. [ALP](docs/ALP-INTELLIGENCE.md) · [RC3](docs/ALP-RC3.md) |
| **A1 verification** | Station-aligned forecasts, time windows and instrumental QC; raw provider-grid, provider-adjusted and experimental terrain-correction variants. [A1 protocol](docs/FORECAST-LEDGER-P0-A1.en.md) |
| **Zone packages** | Verifiable snapshots, installation and offline HTML reports. [Guide](docs/ZONAS-MODULARES.en.md) |

The new Pyrenees console is the primary entry point defined in the repository since 16 December 2026. The [classic console](https://bionic0x.github.io/meteoportinatx/pirineo/clasica/) remains available; the former `/pirineo/v2/` redirects to the main console. The ten-day ski report can be installed using `python3 src/pirineo_esqui.py instalar parte.json`; its agent is not part of automated deployment. English documentation is available, but full interface translation is not yet demonstrated.

## Scientific laboratory · reproducible evidence

[**Scientific evidence index (SCIENCE.en.md)**](SCIENCE.en.md) preserves the historical milestones, ALP RC4/H10 experiments, METEOREGIONAL, GEO-OBS, WFJ/H11, native atmospheric comparisons and satellite pilots, including original run and PR references. Numerical conservation and replay do not establish predictive skill.

## Operational status · 20 December 2026

See [generated STATUS.md](STATUS.md) for release metadata and [OPERATIONS.en.md](OPERATIONS.en.md) for dated deployment measurements, archive recurrence, the maturity matrix and acceptance gates. Operational and predictive readiness remain NO GO; no continuous monitoring or official warning service is guaranteed.

## Priorities and acceptance gates

See the [operational roadmap](OPERATIONS.en.md#priorities-and-acceptance-gates) and [release gate #500](https://github.com/bionic0x/meteoportinatx/issues/500) / [research gate #501](https://github.com/bionic0x/meteoportinatx/issues/501).

## Sources, permissions and confidence

Technical availability does not grant permission to acquire, store or redistribute data. PORTUS is under precautionary quarantine: the internal API is not queried and its series and derivatives are not published. Marine models and other compatible sources remain separate. Private research requires product- and destination-specific permission; it does not reactivate the public engine. [Private research](docs/PORTUS-PRIVATE-DRIVE.md).

The Pyrenean console integrates AEMET, Meteocat XEMA and Météo-France DPObs. A publication on 11 November 2026 included observations from all three networks and the French hourly archive; subsequent availability depends on providers, credentials and the freshness of each measurement. Pyrenean radar and satellite viewers are external: check their coverage and age. In RainViewer, the mosaic timestamp does not guarantee the timestamp of each radar.

[**ClimayNievePirineos**](https://www.climaynievepirineos.com/estaciones/UsoYCaracteristicasCYNP.htm) is a private, unofficial network whose author permits data sharing with source attribution or a link to the station. The article does not establish a maximum frequency for automated requests. The inventory includes 11 additional stations in Aran and Ribagorza alongside four in Andorra; their coverage and availability are not assumed. [OBS-NET](docs/OBS-NET.md). The connector retains a project-specific activation control: `permisos/cnp.json` or, only in a private local environment, `CNP_PERMISSION_VERIFIED=1`; this is not a prohibition stated in the article. [Conditions record](docs/CNP-PERMISO-20261111.en.md).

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
python3 scripts/integrity.py --check   # deterministic SHA-256 list; published with each build, not committed
```

You can also create profile templates, install packages and inspect evidence with `zone template`, `zone install` and `evidence`. [Commands and contracts](docs/ZONAS-MODULARES.en.md).

## Under the hood

| Component | Purpose |
|---|---|
| `src/portinatx_degen.py` | Coastal engine: radar, observations, warnings, marine models and private forensics; PORTUS suspended. |
| `src/pirineo.py` and `src/pirineo_meta.py` | Mountain engine: terrain, profiles, snow and ensembles. |
| `src/atmospheric_core.py` | Shared atmospheric core; parity covers only the block tested with synthetic inputs. |
| `src/nowcast.py` and `src/nowcast_backend.py` | Orchestration, local server and read-only backend. |
| `src/public_fetch.js` | Consistent domain loading and static fallback. |
| `src/pirineo_app.html`, `src/pirineo_clasica.html` and `src/pirineo_esqui.py` | Pyrenees console with the Snow and skiing tab, and the previous console; contract, validation and installation of the ski report. |
| `src/route_engine.js` and `src/pirineo_ruta.html` | Private in-browser GPX route planner. |
| `scripts/build_site.py`, `scripts/build.py` and `scripts/integrity.py` | Website, portable application and SHA-256 integrity. |
| `scripts/nwp_capture.py` and `scripts/nwp_archivo_release.py` | Prospective forecast capture (NWP-05) with per-model cycle verification and a Releases archive that never overwrites. |
| `scripts/nwp_evolucion.py` | Run-to-run forecast evolution: drift, flip-flop and convergence by level, variable and point, with vector wind (experimental; [NWP-EVO](docs/NWP-EVOLUCION.md), Spanish). Analysis following valid captures via `nwp-evolucion.yml`. |
| `src/alp_intelligence.py`, `scripts/alp_*.py` | Ski operations laboratory, digital twin, H10 snowpack scenarios, RC3/RC4 archive and private replays. |
| `src/ledger_a1_scoring.py`, `scripts/nwp_station_*.py` | Experimental station-aligned verification and forecast variants. |
| `tests/` | Synthetic engine, interface and contract regressions. |

CI checks Python 3.10 and 3.11, JavaScript tests, integrity and the portable application build. Synthetic tests do not calibrate a forecast or guarantee external source availability.

The repository also configures seven [Codex agent divisions](docs/agency-agents.en.md): data, geospatial, backend, operations, quality, interface and security. These are profiles for compatible sessions; they do not create persistent agents or schedule work by themselves. Claude Code also has a project agent, `parte-esqui-pirineo` (`.claude/agents/`).

[Architecture](docs/ARQUITECTURA-UNIFICADA.en.md) · [Release notes](docs/RELEASE-NOTES.en.md) · [Assessment and roadmap](docs/EVALUACION-MODELO-USOS-POTENCIAL.en.md) · [Modular zones](docs/ZONAS-MODULARES.en.md) · [Algorithm parity](docs/PARIDAD-ALGORITMOS.en.md)
