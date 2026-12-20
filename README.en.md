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

<details>
<summary>Reference milestones from 19 December (historical evidence)</summary>

| Verified milestone | Evidence |
|---|---|
| ALP RC4: retrospective M0/M1 reconstruction | 92 common AROME hours (46 per station), 8 original objects verified and new private receipt with readback |
| H10: IFS72 thermodynamic replay | 5 original ZIPs restored, 223 fields decoded, 38 complete 72-hour simulations |
| H10: physical sensitivity | 190 retention trials, 342 initial-state trials, 90 natural/produced-snow trials, 180 stability trials and 950 SWE × retention trials, including controls |
| METEOREGIONAL | Experimental 5D engine merged; 27 regional originals verified in Drive; solar restoration of 2 nodes and 8 DEM tiles |
| GEO-OBS | Authenticated CDSE raster sample; CMEMS catalogue and diagnostic contract; openEO research |
| Continuity | 18 ALP seeds migrated to archive Release, SHA-256 at publication and Render Free parity verified for its deployed revision |

</details>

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

<details>
<summary>Historical applied research and implementation details (through 19 December)</summary>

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

**Security and continuity.** [#280](https://github.com/bionic0x/meteoportinatx/pull/280) fixes two unsafe workflow interpolations; the review of PR-triggered write permissions remains open in [#259](https://github.com/bionic0x/meteoportinatx/issues/259). [#282](https://github.com/bionic0x/meteoportinatx/pull/282) adds SHA-256-verified preservation of 18 ALP seeds expiring on 16 January 2027; [#283](https://github.com/bionic0x/meteoportinatx/pull/283) implements restoration from the archive Release. Migration of all 15 workflows (27 artifact downloads and two REST downloads) is merged, and all 18 seeds have been restored from the Release with SHA-256 verification. [#286](https://github.com/bionic0x/meteoportinatx/pull/286) generates integrity manifests at publication from tracked files and records the exact commit; no redundant manifest is maintained in Git.

</details>

## Scientific laboratory · reproducible evidence

The results below belong to frozen research campaigns. **Synthetic CI, numerical conservation, reproduction from original inputs and observed predictive skill are four distinct levels of evidence.** UNKNOWN states, common denominators and source references are retained; simulations are not observations and ensemble fractions are not calibrated probabilities.

### ALP RC4: station-aligned meteorology

The XEMA profile pilot preserves original responses, native coordinates, requested and rechecked cycles, UTC windows, pressure and variable-specific QC. [19 December capture](https://github.com/bionic0x/meteoportinatx/actions/runs/50512711271): 11 of 15 requests, 8 objects (6 unique hashes), archive and readback verified. All 252 candidate vertical-interpolation intervals were null: AROME DP/Z3 and GFS DP were below model terrain; GFS Z3 lacked a valid lower level. GFS025 returned missing surface temperature, humidity, pressure and wind; ICON-EU did not complete cycle identification and Z9 failed during transport. No HTTP 429 attribution without evidence.

- **M0/M1 and vertical profiles:** [#462](https://github.com/bionic0x/meteoportinatx/pull/462) separates native temperature and fixed 6.5 K/km lapse rate from physical interpolation. No extrapolation below terrain or relaxation of the 1,500 m maximum gap. [#468](https://github.com/bionic0x/meteoportinatx/pull/468) verifies new sealed baselines.
- **Private replay:** [#467](https://github.com/bionic0x/meteoportinatx/pull/467), [run 50518051245](https://github.com/bionic0x/meteoportinatx/actions/runs/50518051245), 92 common raw/fixed hours (46 DP and 46 Z3), 8 objects verified and new SHA-256 result with readback. This is retrospective reconstruction; the original seal does not independently attest prospective time. No matched observations or valid scores.
- **Terrain and observations:** M2/M3 add candidate TPI, directional Sx and microclimate corrections. Denominators must not be mixed; observed Tw is blocked until pressure reference is certified ([#397](https://github.com/bionic0x/meteoportinatx/pull/397)). The replay windows first mature between 21 and 23 December; explicit V QC, common-support comparison and out-of-sample validation remain pending.
- **Native NOAA GFS:** [#471](https://github.com/bionic0x/meteoportinatx/pull/471) proposes a 0.25° GRIB2 pilot, 19 Dec 06 UTC cycle, three bounded requests (+12/+15/+18 h), six surface fields, ecCodes and private archive. CI and real download pending; neither an operational provider nor hourly means.

### H10: snow, energy and snowmaking

The laboratory extends H9 mass balances into an enthalpy kernel that conserves mass and energy, with shortwave and longwave radiation, turbulent fluxes, melting/refreezing, liquid storage, drainage and natural/produced-snow deposition. Density and volume, reservoir, hydraulic dispatch and mass/enthalpy transfer modules explicitly separate their balances. Atmospheric stability and weak-wind policies are optional experiments, not calibrated default changes.

**IFS72 reconstruction:** 18 Dec 2026 06 UTC cycle, five private originals, 125 atmospheric + 48 radiative + 50 precipitation fields. Total/snow accumulation differences contain packing residuals; joint optimization imposes nonnegative increments and endpoint error bounds at every time. Nine feasible trajectories are not nine equiprobable realizations. Non-snow precipitation is not automatically rain. [#431](https://github.com/bionic0x/meteoportinatx/pull/431) · [#435](https://github.com/bionic0x/meteoportinatx/pull/435) · [#437](https://github.com/bionic0x/meteoportinatx/pull/437).

| Actual frozen-input experiment | Result and scope |
|---|---|
| [Private H10 replay, 50511102022](https://github.com/bionic0x/meteoportinatx/actions/runs/50511102022) | 223/223 fields, 36 trials + 2 controls, 72 h; maximum mass residual 1.70e-12 kg/m², energy residual 1.47e-8 J/m². Hypothetical initial SWE 100 mm; final SWE 107.472–107.474 mm snow only and 107.728–107.961 mm with assumed liquid at 0 °C. Control 100.559 mm. |
| [Strict H10 acceptance](https://github.com/bionic0x/meteoportinatx/actions/runs/50513826949) | PASS for 223 fields and 38 trials; neither physical nor operational certification. |
| [Wet-bulb and wind #445](https://github.com/bionic0x/meteoportinatx/pull/445) | Native IFS cell: 34/72 eligible hours at Tw ≤ −2 °C and 8/72 at Tw ≤ −4 °C. Hypothetical dispatch: 234/80 m³ and 163.8/56 t deposited by threshold. Not measured output or certified windows for individual guns. |
| [P4 retention, 50512686519](https://github.com/bionic0x/meteoportinatx/actions/runs/50512686519) | 180 trials + 10 controls, 1–8% retention and two timesteps. At initial SWE 100 mm, no drainage under tested assumptions from 3% upwards. Not a universal value. |
| [P4.2 initial state, 50515728690](https://github.com/bionic0x/meteoportinatx/actions/runs/50515728690) | 324 trials + 18 controls, initial SWE and cold-content sensitivity; private archive verified. |
| [Natural and produced snow, 50516737275](https://github.com/bionic0x/meteoportinatx/actions/runs/50516737275) | 90 complete trials, five production cases and two timesteps, restored originals and control receipt; dry deposition or assumed 15% liquid. Private archive verified. |
| [P5 stability, 50517182011](https://github.com/bionic0x/meteoportinatx/actions/runs/50517182011) | 144 trials + 36 neutral controls, numerical acceptance PASS, 223 fresh fields. |
| [P4.4 SWE × retention, 50517952067](https://github.com/bionic0x/meteoportinatx/actions/runs/50517952067) | 900 trials + 50 controls, 223 fresh fields: at initial SWE 25 mm no tested capacity prevents drainage; at 50 mm the lowest tested no-drain capacity is 8%, at 100 mm 2–3% depending on phase, at 200/400 mm 1%. Conditional on cycle and initialization, not a universal parameter. |

The P5/P4.4 preservation registry is merged ([#474](https://github.com/bionic0x/meteoportinatx/pull/474)); [write and readback 50518769294](https://github.com/bionic0x/meteoportinatx/actions/runs/50518769294) remain pending at the cutoff. The 120/300 s comparisons quantify timestep sensitivity; numerical closure does not measure forecast error. Observed initialization, calibration of albedo, density, exchange and retention, and validation of SWE, depth, temperature and drainage remain pending. H10 does not control machinery.

### METEOREGIONAL and GEO-05: from grids to pistes

[#319](https://github.com/bionic0x/meteoportinatx/pull/319) merges the experimental 5D engine: 60 requested locations, IFS, ICON-EU and AROME, local-day aggregation with DST, point maps on GLO-30, vertical diagnostics, ensembles and common support. It includes SLR/Kuchera, phase, direct/diffuse radiation and horizon, albedo, conservative mobile-snow transport, native wind and directional Sx, terrain barriers and Masella asset/unique-node replays. Experimental acquisitions are bounded and manual; a point map is not validated spatial interpolation.

Verification networks incorporate XEMA instrument documentation, French nivo-meteorological observations and SMA/FEDA evidence; station identity, snow semantics, QC, 06 UTC windows and member coverage are checked before scoring. Measured depth does not become SWE without density evidence. Pre-event plans are distinct from mature pairs. The **27 regional originals** have complete private readback ([50517894774](https://github.com/bionic0x/meteoportinatx/actions/runs/50517894774)); migration of all consumers remains open.

[#449](https://github.com/bionic0x/meteoportinatx/pull/449) and [#458](https://github.com/bionic0x/meteoportinatx/pull/458) verify solar restoration of two nodes and eight DEM tiles. The original contains 7,344 member-hours with radiation closure, but initial geometric processing completed only 6/51 members at Font-Romeu, Les Angles and Formiguères and 34/51 at Pal Arinsal. Native geometry correction has been developed; raw coverage is not slope-projected coverage.

GEO-05 extends Grandvalira with an offline PBF importer ([#420](https://github.com/bionic0x/meteoportinatx/pull/420)), 573 frozen candidates, 17 elevation/aspect strata and 11 with controlled geometric association ([#456](https://github.com/bionic0x/meteoportinatx/pull/456)). [#469](https://github.com/bionic0x/meteoportinatx/pull/469) is merged; [replay 50518615071](https://github.com/bionic0x/meteoportinatx/actions/runs/50518615071) restores two private originals and evaluates 28 candidates × 72 h per model (2,016 candidate-hours). Joint support: IFS 1,421/2,016, ICON-EU 283/2,016, AROME France 356/2,016; AROME HD and GFS025 0/2,016. This does not certify actual snowgun inventory, power, flow or production.

### GEO-OBS / 0.8.0: spatial and marine observations

| Research line | Evidence and gate |
|---|---|
| GEO-OBS-01 CDSE | [E1b 50501719736](https://github.com/bionic0x/meteoportinatx/actions/runs/50501719736): four products, 15 roles and 30 32×32 raster windows, authenticated reads verified; receipt preserved in Drive by [#426](https://github.com/bionic0x/meteoportinatx/pull/426). E1b review and AOI coverage pending; E2 not tested, candidate lineage, not ledger-eligible. Full rasters were not archived. |
| GEO-OBS-02 CMEMS | [#413](https://github.com/bionic0x/meteoportinatx/pull/413) and [#432](https://github.com/bionic0x/meteoportinatx/pull/432): eight catalogue identifiers and SST/anomaly diagnostic contract with sea mask and units. No authenticated subset download or PORTUS reactivation. |
| GEO-OBS-03 openEO | [#441](https://github.com/bionic0x/meteoportinatx/pull/441): P2 metadata research and Grandvalira forensic protocol; no validated spatial coverage or promotion to production. |

### Progress and limitations · 20 December

| Track | Evidence and next gate |
|---|---|
| Native AROME | [#657](https://github.com/bionic0x/meteoportinatx/pull/657) merged into main to preserve the 51-GRIB ZIP (849,441,966 bytes). [#663](https://github.com/bionic0x/meteoportinatx/pull/663) documents upload/readback in run [50642760565](https://github.com/bionic0x/meteoportinatx/actions/runs/50642760565) and proposes independent Drive-only restoration; still open. |
| AROME / ICON / IFS | [#642](https://github.com/bionic0x/meteoportinatx/pull/642) merged into a staging branch, not directly into main. Snow water-equivalent contrast on explicit temporal support; [#667](https://github.com/bionic0x/meteoportinatx/pull/667) and [#671](https://github.com/bionic0x/meteoportinatx/pull/671) open for common windows and instrumental support. No certified score. |
| H11 / WFJ | [#648](https://github.com/bionic0x/meteoportinatx/pull/648) merged exclusively into 0.8.0-dev: physical eligibility and common-support H10/H11/persistence audit. [#610](https://github.com/bionic0x/meteoportinatx/pull/610) and [#653](https://github.com/bionic0x/meteoportinatx/pull/653) open: hydraulic memory and mesh sensitivity. [#660](https://github.com/bionic0x/meteoportinatx/pull/660) merged into the experimental adaptive-mesh branch (not main): isolated conservative operator without time-integration coupling. [#672](https://github.com/bionic0x/meteoportinatx/pull/672) proposes SSA and hydraulic-memory conservation, with synthetic tests. No overall winner or physical promotion. |
| GEO-OBS / marine | [#662](https://github.com/bionic0x/meteoportinatx/pull/662) merged into the native research branch: reported independent replay of 9,687,131 bytes and 14,256 identical packed cells. Original failure [50640373046](https://github.com/bionic0x/meteoportinatx/actions/runs/50640373046) preserved. [#674](https://github.com/bionic0x/meteoportinatx/pull/674) adds a candidate capture-specific SST parity gate requiring private replay; still open. Does not reactivate PORTUS or certify oceanographic accuracy. |
| LI/FCI/VIIRS satellite | PRs #652/#654 describe synthetic tests, without a validated real sample; [#669](https://github.com/bionic0x/meteoportinatx/pull/669) now merges the manual Earthdata verification workflow into main; no authenticated download has been verified. [#673](https://github.com/bionic0x/meteoportinatx/pull/673) proposes the ATL24.003 decoder and EUMDAC 4.0.0 package check on the experimental branch; no real HDF5 or OAuth2 demonstrated. Local authentication does not establish CI credentials, redistribution permission, coverage or operational latency. Private archive, restore and 17–20 Oct DANA replay remain pending. |

Merge statuses refer to the indicated branches. Results reported in linked PRs and issues are audit references, not a new download or revalidation of their artifacts.

## Operational status · 20 December 2026

| Layer | Latest reference evidence and limits |
|---|---|
| Code | [#651](https://github.com/bionic0x/meteoportinatx/pull/651) merged into main: 0.7.2 candidate; v0.7.2 tag not yet verifiable. Documentation baseline [6230848](https://github.com/bionic0x/meteoportinatx/commit/6230848f480345713904ad9a6b500c0f86aa9e00) includes #669; [CI 50645127489](https://github.com/bionic0x/meteoportinatx/actions/runs/50645127489) queued at review. |
| Pages / Render Free | [#500](https://github.com/bionic0x/meteoportinatx/issues/500) records exact 19 Dec parity for [79c9c648](https://github.com/bionic0x/meteoportinatx/commit/79c9c648741cce05a58d11668847d7a78a7401d3): [Pages 50532162842](https://github.com/bionic0x/meteoportinatx/actions/runs/50532162842) and [probe 50533748005](https://github.com/bionic0x/meteoportinatx/actions/runs/50533748005), 1,735 SHA-256 records, API/CORS and both domains FRESH at that cutoff. Do not extrapolate to current main; Render Free is ephemeral, with no SLA. |
| Continuity | #500 documents 8/10 consecutive CLOUD-03 captures and independent restoration of 12/12 originals; `archive.yml` and weekly restoration do not yet establish gate #257. Do not confuse distinct archives. |
| Science | #500 records 136 MF MATCHED_EXPERIMENTAL pairs out of 12,477 windows, zero official ledger entries; H10.6 has synthetic control and restoration, not instrumental validation. |
| Sensitive sources | PORTUS remains quarantined; LI/FCI/VIIRS are pilots. UNKNOWN on missing data or permissions. |
| Security | [#259](https://github.com/bionic0x/meteoportinatx/issues/259) open; [#636](https://github.com/bionic0x/meteoportinatx/pull/636) merged to isolate secret-bearing AEMET acquisition. CI and manifests do not substitute for security auditing or scientific validation. |

Deployment has not been recertified during this documentation review. Code, publication, restoration and observation baselines are independent. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

<details>
<summary>Previous operational reference (19 December; historical, not current)</summary>

## Operational status · 19 December 2026

| Layer | Status and evidence |
|---|---|
| Code | Historical evidence predates the 0.7.2 candidate; see current status above. |
| GitHub Pages | Snapshot publication; [50515809596](https://github.com/bionic0x/meteoportinatx/actions/runs/50515809596) completed on 19 Dec. #319 publication [50518228573](https://github.com/bionic0x/meteoportinatx/actions/runs/50518228573) pending at this cutoff. Six-hour cadence and continuous surveillance are not guaranteed. |
| Render Free | LIVE at [3aa1717](https://github.com/bionic0x/meteoportinatx/commit/3aa1717cefc47eb6ffd7865dd72b3d6542001ef8), #450; [parity 50512846552](https://github.com/bionic0x/meteoportinatx/actions/runs/50512846552) PASS for that commit. Main has since advanced. |
| Resilience | #318 limits cache and #317 retention; metadata workers reduced to one. #436/#442 reuse intact fresh Pages generations without redundant acquisition; #444/#450 improve startup and permit explicit partial coverage without replacing a valid generation with an incomplete one. Free plan, ephemeral storage, autodeploy disabled; no SLA. |
| NWP-05/EVO and A1 | Actual captures, OK-cycle comparisons, ledger and experimental metrics. Private A1 archive cron defined; sustained series, independent ledger restoration and official calibration not yet established. |
| Private archive | RC3 bootstrap/refresh, H10 original restoration, 27 regional ZIPs and RC4 92-record replay with readback. 18 ALP seeds restored from archive Release, distinct from private storage. No guarantee of recurrent archiving across all domains. |
| RC4/H10 | Scientific contracts and replays merged; zero certified prospective score in 19 Dec RC4 capture. H10 demonstrates balances and sensitivity, not observational validation. |
| PORTUS / lightning | PORTUS suspended as a precaution; affected channels UNKNOWN. MTG-LI and other sources depend on credentials, permissions and freshness. No guaranteed public lightning coverage. |
| Quality and integrity | Dedicated and unified CI for #467/#468 passed; #471 new CI pending after ecCodes unit fix. SHA-256 generated at publication (#286); not a substitute for penetration testing, scientific validation or HTTP parity. |

Reviewed code baseline: [c2f514e](https://github.com/bionic0x/meteoportinatx/commit/c2f514e9e238288e667293a07b03e9b2e6a4e1fd), includes #319, #469 and #474. Measurements are specific to their runs, not certification of the entire deployed branch. [Actions](https://github.com/bionic0x/meteoportinatx/actions) · [Issues](https://github.com/bionic0x/meteoportinatx/issues).

</details>

## Priorities and acceptance gates

| Priority | Next gate |
|---|---|
| P0 · 0.7.2 | Exact-SHA acceptance and tag publication under [#500](https://github.com/bionic0x/meteoportinatx/issues/500); distinguish software release from operational GO. |
| P0 · Continuity | Restore AROME from Drive on a clean runner (#663); complete recurrence and restoration of the applicable archive (#257), check Pages/Render and candidate manifest. |
| P0 · RC4 / H10.6 | Recover mature QC observations with independent time witnesses; compare M0–M3 and H9/H10 on common support; resolve pressure and vertical coverage (#399, #261, #480). |
| P0 · Security | Preserve protections, least privilege, originals and failed receipts; complete audit #259. |
| P1 · 0.7.3 | Reconcile NEXUS after publishing 0.7.2 (#658), with exact CI and no implicit weight changes. |
| P1 · 0.8.0 | #501: spatial support, independent validation and recurrent restoration; H11/WFJ: temporal/spatial convergence, SSA/LWC hydraulics, surface temperature, albedo, SWE and drainage. |
| P1 · Satellite and marine | Validate authorized LI/FCI/VIIRS and marine acquisition, provenance, coverage, units, latency, archive and recovery; DANA replay without retrospectively constructing prospective forecasts. |

The public NWP archive preserves responses and derivatives without overwriting; it is not private storage. The optional `METEO_BACKEND_URL` bridge requires coherent snapshot fallback. Continuous monitoring and alert delivery are not guaranteed.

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
