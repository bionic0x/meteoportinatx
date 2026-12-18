# MeteoPortinatx

[Español](README.md) · **English**

### Local meteorology. From the Mediterranean to the Pyrenees.

Weather behaves differently on opposite sides of a mountain and inside and outside a sheltered cove. A thunderstorm can pass close to Portinatx without bringing rain ashore yet transform sea conditions; in Cerdanya, a temperature inversion can separate rain from snow within a few hundred metres of elevation.

**MeteoPortinatx is an open-source regional weather observatory and research laboratory.** It combines observations, numerical forecasts, physical geography and verification tools to understand weather at local scales. From Ibiza's coast to the ski areas of the Pyrenees, its purpose is to turn scattered data into evidence for decisions, then test what the forecasts got right.

[**Open the observatory**](https://bionic0x.github.io/meteoportinatx/) · [Portinatx](https://bionic0x.github.io/meteoportinatx/portinatx/) · [Pyrenees](https://bionic0x.github.io/meteoportinatx/pirineo/) · [Decide](https://bionic0x.github.io/meteoportinatx/decidir/) · [Routes](https://bionic0x.github.io/meteoportinatx/pirineo/ruta/)

> Decision support, not an official warning service. Official warnings take precedence. Unknown conditions do not mean absence of danger.

## The observatory

| Domain | What it helps investigate |
|---|---|
| **Portinatx and Ibiza** | Convection, rainfall, radar, wind, gust fronts, waves, buoys, sea level and currents. Regional observations are distinguished from conditions inside the cove. |
| **Eastern Pyrenees** | Cerdanya, Capcir, Andorra and Haute-Ariège: atmospheric profiles, terrain, inversions, precipitation phase, snow, high-altitude wind and ensembles. SEPI's scientific reference domain. |
| **Central Pyrenees** | Val d'Aran and Alta Ribagorza (Benasque), active comparison domains in the code. Tena and Jacetania remain prepared but inactive. |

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

## Applied research: from forecasts to terrain

**ALP Intelligence** reuses GEO-05 and the existing weather engine rather than introducing a second one. Its digital twin combines terrain, candidate piste/lift geometry and frozen atmospheric fields. The 3D view and time controls explore exposure and scenarios; they do not certify open routes or piste conditions. H9 simulates snow water equivalent, compaction, melt, retention and artificial snow under explicit initial conditions; it neither measures the existing snowpack nor establishes actual production. [Digital twin](docs/ALP-TWIN-CONSOLIDATION.md) · [H9](docs/ALP-H9-SNOWPACK.md).

RC3 is merged (PR [#226](https://github.com/bionic0x/meteoportinatx/pull/226)); all five verification workflows passed. The documented end-to-end smoke restored 192 profiles, 15,707 vertices and 240 hours. The XEMA observation pilot recorded 3,865 rows, only 19 with explicit V quality flags. The private Drive archive subsequently passed bootstrap with readback ([50086603199](https://github.com/bionic0x/meteoportinatx/actions/runs/50086603199)) and a complete refresh and restoration ([50086921980](https://github.com/bionic0x/meteoportinatx/actions/runs/50086921980), `remote_readback_verified=true`). This establishes actual operation, not yet schedule continuity or an operational release.

**RC4 — scientific comparison and audit.** The pilot includes four XEMA stations, including la Tosa d'Alp (2,478 m). It compares temperature and wet-bulb temperature using raw model, fixed lapse-rate and vertical interpolation variants as applicable, on common samples. IFS025 produced 71 hourly intervals per variable and point; complete T and Tw variants coincided only at Malniu and Cadí Nord. GFS025 returned null surface fields. None of the 2,986 targeted XEMA rows had an explicit V quality flag: there are no mature pairs yet. [RC4 science](docs/ALP-RC4-SCIENCE.md).

RC4 adds snow water-equivalent mass-balance scenarios and economic evaluation tied to dated operator declarations. Browser testing passed at 1,280, 390 and 320 pixels without document overflow or errors in the tested flow. It exposed a bottleneck of 125.6 ms median synchronous redraw time at mobile viewport width on the CI runner; subsequent terrain optimisations and new performance tests are in the code but have not been verified in this review. This is not a physical phone benchmark, WCAG certification or penetration test. [Scenarios and audit](docs/ALP-RC4-SCENARIOS-AUDIT.md).

**A1** extends prospective verification with station identity, run provenance, UTC windows, prediction variants and frozen references. Acquisition and restoration pilots remain separate from the official ledger; experimental scoring reports errors and denominators, not certified skill. The candidate 2015–2024 climatology has a source-version gate: coverage alone does not qualify it as a reference. [A1 archive](docs/FORECAST-LEDGER-P0-A1-ARCHIVE.en.md) · [Scoring](docs/FORECAST-LEDGER-P0-A1-SCORING.en.md) · [Climatology](docs/FORECAST-LEDGER-P0-A1-CLIMATOLOGY.en.md). A1.5c preserves the original historical package and audits coverage at 5, 8 and 10 valid years per bin; hash changes in two files remain semantically unresolved. A1.5d adds diagnostics for IFS025 ENS (51 members), GEFS (31) and ICON-EU EPS (40), with provenance checks, complete member rosters and three-hour precipitation totals. CRPS, Brier and BSS primitives are tested synthetically; member fractions are not calibrated probabilities. [Version review](docs/FORECAST-LEDGER-P0-A1-CLIMATOLOGY-REVIEW.en.md) · [Ensembles](docs/FORECAST-LEDGER-P0-A1-ENSEMBLES.md).

**GEO-05 and SEPI** extend the research to Ax 3 Domaines and a separate western terrain domain. Eastern results are not extrapolated to Aran, Benasque or the rest of the Pyrenees without independent validation. [Ax](docs/GEO05-AX-3-DOMAINES.md) · [Western terrain (Spanish)](docs/PIRINEO-RELIEVE-OESTE.md).

**ALP H10 — snow, resources and decision laboratory.** Merges [#269](https://github.com/bionic0x/meteoportinatx/pull/269) and [#278](https://github.com/bionic0x/meteoportinatx/pull/278) consolidate snowmaking control with hysteresis and hydraulic/electrical constraints, discrete sector optimization, prospective depth and SWE verification at 24/48/72 h, dated operator declaration history and a budget-constrained ten-day ski calendar optimizer. The coupled H10-RC1 replay preserves hourly snowpack and reservoir state and checks mass, water and production balances. Optimization and verification modules are independent: automatic coupling to the replay is not assumed. Scenarios use explicit inputs and synthetic tests; they establish neither actual snow, current tariffs, autonomous machinery control nor predictive skill.

**Atmospheric coverage.** In RC3 private refresh [50160296886](https://github.com/bionic0x/meteoportinatx/actions/runs/50160296886), GFS returned 20,900/20,900 usable piste-hours for Masella and 13,200/13,200 for La Molina; ECMWF IFS025 returned zero at both. Explicit vertical QC was merged in [#264](https://github.com/bionic0x/meteoportinatx/pull/264). Isolated ICON-EU and AROME HD profile probes ([#279](https://github.com/bionic0x/meteoportinatx/pull/279)), ICON-EU comparison in the RC4 pilot ([#281](https://github.com/bionic0x/meteoportinatx/pull/281)) and the radiative coverage probe ([#275](https://github.com/bionic0x/meteoportinatx/pull/275)) extend the laboratory, not production providers. Actual coverage, cycle provenance and instrumental matching remain separate gates; terrestrial solar radiation is not a substitute for downward longwave radiation.

**A1 archive and resilience.** [#273](https://github.com/bionic0x/meteoportinatx/pull/273) integrates incremental A1 package copying to Drive, with a three-hour cron, immutable objects, capture receipts and restoration on a separate runner. Recurrence and restoration of the official campaign have not been established here. [#274](https://github.com/bionic0x/meteoportinatx/pull/274) prevents a regional HTTP 429 from blocking all of Pages: the affected zone publishes UNKNOWN without reusing an old report as current. [#277](https://github.com/bionic0x/meteoportinatx/pull/277) accepts hashed RainViewer radar paths; [#276](https://github.com/bionic0x/meteoportinatx/pull/276) validates GeoTIFF before bathymetry decoding. The fixes require verification against the next published snapshot.

**Security and continuity.** [#280](https://github.com/bionic0x/meteoportinatx/pull/280) fixes two unsafe workflow interpolations; the review of PR-triggered write permissions remains open in [#259](https://github.com/bionic0x/meteoportinatx/issues/259). [#282](https://github.com/bionic0x/meteoportinatx/pull/282) adds SHA-256-verified preservation of 18 ALP seeds expiring on 16 January 2027; [#283](https://github.com/bionic0x/meteoportinatx/pull/283) documents restoration from the archive Release and proposes migrating the 15 consuming workflows. Migration is not included in this review's code baseline.

## Operational status · 18 December 2026 · morning review

| Layer | Status and evidence |
|---|---|
| Code | Working version **0.7.0-dev** on `main` (single source `src/meteo_version.py`); last declared release 0.6.0. No new release: what Render or Pages serve is verified separately, with a date. |
| GitHub Pages | Snapshot publication, not streaming. The six-hour schedule is not guaranteed: between 10 November and 7 December, roughly two publications per day and gaps of up to 39.5 hours were observed. Check the issue time in each view. |
| Render Free | LIVE deployment confirmed on 17 December at 16:39 CET, commit [abf9bed](https://github.com/bionic0x/meteoportinatx/commit/abf9bed3380867dc663be9c4577e530c5200b039) (#237, A1 probabilistic diagnostics). Behind main; end-to-end HTTP not rechecked. |
| Availability | Render may sleep, return errors during startup and uses ephemeral storage. Autodeploy is disabled; the service has no configured health check despite the blueprint specifying one. |
| NWP-05 / EVO | Real captures began on 15 December, with a public archive in monthly Releases. Target cadence of two hours, with chained dispatch and cron fallback; continuity is unproven. Only OK cycles feed run-to-run comparison. |
| Scientific verification | Ledger, CRPS, episode-level metrics and persistence comparison are implemented; A1 extends acquisition, matching and experimental scoring. The official campaign and out-of-sample calibration remain unproven. |
| Private persistence | Drive is the selected destination; ALP RC3 and A1 workflows include archive and restoration checks. ALP has verified bootstrap and actual Drive restoration; sustained scheduling and independent A1 ledger restoration remain unproven. |
| ALP RC3 | Private bootstrap and refresh verified; explicit vertical QC: zero ECMWF coverage in the cited replay. Schedule continuity and operational release remain unproven. |
| ALP RC4 | Instrumental pilot with ICON-EU added; zero mature pairs in the first capture. Scientific validation pending. |
| ALP H10 | H10-RC1 and H10.4–H10.8 modules merged as an experimental laboratory; no observational validation or autonomous operation. |
| PORTUS | Public acquisition and redistribution suspended pending verifiable permission. Affected channels remain UNKNOWN; private research uses an isolated, permission-gated adapter. [Policy (Spanish)](docs/PORTUS-P0-2026-12-16.md) |
| Quality | Unified regression [50275734496](https://github.com/bionic0x/meteoportinatx/actions/runs/50275734496) passed on `f4cfa40`; Pages publication [50275734623](https://github.com/bionic0x/meteoportinatx/actions/runs/50275734623) pending at review time. Synthetic CI is not scientific validation or HTTP verification. [Actions](https://github.com/bionic0x/meteoportinatx/actions). |

Reviewed code baseline: [`f4cfa40`](https://github.com/bionic0x/meteoportinatx/commit/f4cfa404fd0fbf571c5dbe3775b546a730d4ca49). Open priorities: verify Pages and Render parity; resolve ECMWF/GFS coverage and XEMA QC; independently restore prospective archives; migrate ALP seeds before expiration; and obtain mature pairs before calibration. [Issues](https://github.com/bionic0x/meteoportinatx/issues).

The public NWP archive preserves responses and derived data without overwriting; it is not a private data store. The optional read bridge via `METEO_BACKEND_URL` must fall back to a coherent snapshot set if the backend fails. Continuous monitoring and alert delivery are not guaranteed.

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
| `src/alp_intelligence.py`, `scripts/alp_*.py` | Ski operations laboratory, digital twin, snowpack scenarios and RC3 archive. |
| `src/ledger_a1_scoring.py`, `scripts/nwp_station_*.py` | Experimental station-aligned verification and forecast variants. |
| `tests/` | Synthetic engine, interface and contract regressions. |

CI checks Python 3.10 and 3.11, JavaScript tests, integrity and the portable application build. Synthetic tests do not calibrate a forecast or guarantee external source availability.

The repository also configures seven [Codex agent divisions](docs/agency-agents.en.md): data, geospatial, backend, operations, quality, interface and security. These are profiles for compatible sessions; they do not create persistent agents or schedule work by themselves. Claude Code also has a project agent, `parte-esqui-pirineo` (`.claude/agents/`).

[Architecture](docs/ARQUITECTURA-UNIFICADA.en.md) · [Release notes](docs/RELEASE-NOTES.en.md) · [Assessment and roadmap](docs/EVALUACION-MODELO-USOS-POTENCIAL.en.md) · [Modular zones](docs/ZONAS-MODULARES.en.md) · [Algorithm parity](docs/PARIDAD-ALGORITMOS.en.md)
