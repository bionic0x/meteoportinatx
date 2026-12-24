# Release notes

## 0.8.0-dev · experimental line in development (24 December 2026)

Work consolidated in `main` without publishing a release: `main` still identifies itself as v0.7.3, the last published one, and the number will change with the next release. It integrates `main` up to 75c2abd4, keeps the receipts that expire on 26 December and adds the licence review (no line approved), the optical snow uncertainty and a surface pilot without downloads. No new features on the public website. The acceptance gate is still NO_GO: see [0.8.0 acceptance](ACEPTACION-0.8.0-ALPHA.md) and [licences](GEO-OBS-LICENCIAS-0.8.0.md).

## 0.7.3 · stable candidate preparation (21 December 2026)

Draft metadata only. NEXUS, bilingual portal, typed evidence, DANA replay contract, A1 fixed inventory restore contract and native original preservation integrated. Actual DANA acquisition and 24-hour repeat not yet certified. Last published stable v0.7.2. No new tag or acceptance claim. See [acceptance protocol](RELEASE-0.7.3-ACCEPTANCE.md).

## 0.7.3-dev · development preparation (21 December 2026)

NEXUS #658, public documentation portal #699 and typed replay/restoration receipts #700 integrated. Working identifier only; last published stable release remains v0.7.2. No new tag, no claim of exact live parity, predictive calibration or recurrent durability. See [preparation checkpoint](RELEASE-0.7.3-CANDIDATE.json).

## 0.7.0 · published 2026-12-20

Immutable tag `v0.7.0`, commit `79c9c648741cce05a58d11668847d7a78a7401d3`. Owner-authorized software delivery (#500), unified CI and Pages verified; Render/Pages parity verified at the independent 2026-12-19 checkpoint. This does not establish predictive validation, certified recurrent persistence, or replacement of official warnings. Tagged code retained internal development identifier `0.7.0-dev` and last-release identifier `0.6.0`; the discrepancy is reconciled on the next maintenance line without moving the tag.

## 0.7.2 · published 2026-12-20 (UTC)

[Release v0.7.2](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.2), ID 490503462, published at 23:26:54 UTC; immutable tagged commit `ad1fc1009f1561ef16279a3200d123de96227e20`. Exact unified CI [50694502735](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502735) PASS. Independent exact acceptance is not established at this audit; no operational or scientific promotion. Includes satellite pilot code #652/#654/#669/#676/#681 and documentation #675/#677; code integration is not a guarantee of live data or forecast skill. [STATUS](../STATUS.en.md) is the generated metadata view; [OPERATIONS](../OPERATIONS.en.md) records dated deployment evidence. #678 is post-tag.

### Historical prepared ALP candidate

- #618: receipt cutoff, staged XEMA, IFS availability, experimental M2/M3 and wet bulb.
- #619/#639: native AROME evidence, ingest and transport robustness, UI and immutable action references.

No automatic activation of research acquisitions or models. Exact CI, deployment and tag required; no forecast skill certification.

## 0.7.1 · published 2026-12-20

Immutable tag `v0.7.1`, commit `29b9485a94456125815a0656adcde094422c8332`, published 14:23:09 UTC. The acceptance text below is historical.

- #585: 12 synthetic SWE ±20% sensitivity runs, not calibration.
- #600: six publication workflows isolated from PR events.
- #589: effective coastal, mountain 24/72h and 15-day support; missing data are not zero.
- #603: four-site, 51-member, 72h solar replay with strict support gate, not observational skill.
- #605: version reconciliation and bilingual documentation.

Prepared code is not proof of publication. Require published `v0.7.1` tag, exact-commit CI and independent deployment verification. Recurrent persistence and predictive validation remain pending; not a substitute for official warnings. Scientific Releases archives are evidence, not product versions. The following checkpoints are historical.

**Language / Idioma:** [Español](RELEASE-NOTES.md) · English

> **Status at 7 December 2026.** The latest declared release is **0.6.0** (2026-11-11); there is no new release. Everything under “Changes on `main` since 0.6.0” is merged and, except where marked laboratory, shadow or inert, published on GitHub Pages. Full assessment and next steps in [Project status](ESTADO-PROYECTO-2026-12-07.md) (Spanish).

> **17 December 2026 · unified version.** The code on `main` declares a single working version, **0.7.0-dev**, in `src/meteo_version.py` (previously 0.6.0 and 0.6.1 were hand-written side by side). The `-dev` suffix means there is **no release**: the last declared one is still 0.6.0. Product version 0.7 is unrelated to the `lab/v07` laboratory. Until Render is redeployed, the parity check will keep failing (it already failed on the commit) and will now also report that the backend serves 0.6.0.

# Changes on `main` since 0.6.0 (no new release)

## 12 November – 7 December 2026: summary by workstream

About 105 PRs merged since 0.6.0. Published on Pages:

- **Pyrenees:** fine terrain, cold pools and roads (#60); integrated orographic model from Ariège to Andorra (#61); Clima y Nieve Pirineos active with permission and attribution (#104).
- **Precipitation phase (experimental, in the working branch):** cloud glaciation, phase by elevation, snowfall level `null` under ice-free cloud, foehn and wet-bulb interactions, and F3 with ice-free cloud; see `docs/PIRINEO-FASE-PRECIPITACION.md` (Spanish). Thresholds are uncalibrated HYPOTHESES.
- **Official warnings:** per-zone scope, coverage by source, validity and “possible warning” (#65).
- **Mobile and accessibility:** viewport, named charts, level as text and keyboard GPX upload (#63).
- **Decide:** cycle audit sheet in “Investigate the event” (#58); Spanish level labels and triage fixes (#136, #138).
- **Coastal engine:** the rain channel no longer reads the previous day's METAR as current; deployment privacy guard fixed (#136).

Prepared but **not activated** (inert, shadow, simulation or unpublished laboratory):

- **Prospective archive:** chained diary and 90-day campaign (#64), Releases archive (#130) and its audit (#131), vertical profiles (#133), frozen NWP capture by model and member (#113). The scheduled capture is `skipped`: no data is accumulating.
- **Shadow models:** AIFS ENS (#98), CMC/GEPS and MOGREPS-G (#105), provider times and ICON-EU-EPS (#114), cycles against providers and DWD GRIB (#119), wet-bulb ledger (#106), experimental 10-day outlook (#107, #135).
- **Persistence and cloud:** DATA-PERSIST (#91, #96, #110), Google Drive archiving in simulation (#112, #118).
- **Observation:** OBS-NET inventory (#99, #108), inert Davis connectors and B0–B3 QC (#109, #115).
- **Research:** SEPI (protocol, phases 01–05, Earthkit; #62, #66–#76, #78–#80, #90, #97, #134), GEO-07 (#82, #83, #85, #87–#89, #94, #100, #101), Pyrenees model audit (#95), Ante phase D review (#132), GEO-05 snowmaking (#122–#129), ASI-01 2D/3D fields (#120), v0.7 laboratory (#121, #127) and GEO-06 terrain explorer (#81, #93, #102, #111). Unpublished.
- **vNext redesign (#77):** G0 material (#84), visual-state contract and synthetic cases (#86, #92).

None of these changes establishes calibrated forecast skill.

## Detail of what was published after 0.6.0 (12–26 November 2026)

### Phone sensors and haptics

- Experimental `/dispositivo/` view, optional sensors and vibration on cycle transitions. It does not replace official warnings or operate as a background alert. See `docs/DISPOSITIVO-SENSORES.en.md`.


### Pyrenees: integrated orographic model (experimental)

- Terrain domain extended to 42.15–43.05 N × 1.15–2.65 E (Ariège to Foix, Pallars, Canigou). 129 control points: the engine's 32 plus 97 additional points without point forecasts (Ariège, Donezan, Carol and Cerdanya villages; divide summits, Montcalm–Estats, Puigmal, Cadí, Madres and Canigou; passes).
- `core.orografia.estaciones_esqui`: 17 resorts (Grandvalira in two sectors) with published ski range and fraction of the vertical above the effective elevation.
- 14 roads: adds RN20 Tarascon–Ax–L'Hospitalet, D618 Ur–Font-Romeu and D613/D25 Col de Pailhères; Col du Puymorens (42.560 N 1.8075 E) and Collada de Toses corrected; N-260 Martinet–La Seu and CG-3 along the valley floor.
- Divide: each hour the profile with precipitation and the lower elevation wins. The Font-Romeu plateau (Font-Romeu, Bolquère, Odeillo, Eyne and their resorts) becomes divide after the 26-11 snowfall.

### Pyrenees: fine terrain, cold pools and roads (experimental)

- `src/pirineo_orografia.py`: effective snowflake elevation per point (melting under profile precipitation enhanced by Smith and Barstad linear orographic forcing; precipitating hours only) and cold-pool minimum on the Cerdanya, Cerdagne and Capcir basin floors. Terrain tables on a 0.01° (~1 km) grid from a 90 m DEM, in `src/pirineo_orografia.json`, generated by `scripts/build_orografia_pirineo.py`.
- `src/pirineo_carreteras.py`: official incidents from SCT and Bison Futé (fail closed: UNKNOWN, never "road clear"); Andorra and Inforoute 66 as links only; exposure of 11 roads above the effective elevation.
- New `core.orografia`, `core.cubeta_fria`, `core.carreteras` blocks and EXPERIMENTAL `status` entries. Uncalibrated; they do not change warnings or levels. Engine version unchanged (0.6.1). See `docs/PIRINEO-OROGRAFIA-CUBETA-CARRETERAS.en.md`.

### Météo-France key monitoring

- `credential-expiry.yml` also monitors `METEOFRANCE_KEY_EXPIRES` if registered (optional; portal tokens expire according to the duration chosen when they are generated).
- `meteofrance-probe.yml` and `scripts/probe_meteofrance.py` test `METEOFRANCE_API_KEY` against DPObs with the `src/meteo_france_obs.py` connector (#38): catalogue HTTP code and station counts, never the key.
- Météo-France attribution with time of the latest data when its observations are used.

### Issues #7 #8 #9 #10 #11 #18 #20 #21 #23

- **#20/#21** Lightning in its own electrical family: it neither confirms nor is confirmed by rain for `alarm`; its level remains visible. 39/40/42/45 dBZ scale with 1 and 2 strong frames.
- **#8** Actual model-neighbourhood radius (30.2 km, not “±17 km”). Model/buoy waves matched only by buoy and time (±30 min), otherwise `NO_COMPARABLE`. Pyrenean elevations by each point's north/south side.
- **#18/#23** `scripts/check_backend_parity.py` and `backend-parity.yml` workflow (fails if Render does not serve the version in `RELEASE_STATUS.json`). Presence of `AEMET_API_KEY` reported without revealing its value. Official-axis source (`AEMET_CAP+METEOALARM`, `SOLO_METEOALARM`, `NINGUNA`) in `core`, API and views.
- **#10** `src/radar_motion.py`: echo-motion vector, ETA 0–120 min with range and `MOTION_UNKNOWN`. Replaces “approach speed”.
- **#7** `src/ledger_shadow.py`: optional shadow record (`METEO_LEDGER`) of forecasts frozen before their window. PORTUS observations have `qc=UNKNOWN`, so they are not yet scored.
- **#9** No automated access to ClimayNievePirineos unless `CNP_PERMISSION_VERIFIED=1`.
- **#11** Decision view displays the official source and the mountain-side elevation. User evaluation protocol in `docs/EVALUACION-USUARIOS-P1.md` (no sessions conducted).

#### Pyrenees — ERA5-Land climate sidecar (experimental)

A manual generator with synthetic tests and informative 24-hour rainfall notes is included. No actual downloads, provisioned credentials, or impact on warnings or Render Free. CDS format and redistribution terms remain to be validated.

### Pyrenees engine 0.6.1 (coastal parity and mountain physics)

`src/pirineo.py` and `src/pirineo_meta.py` move from 0.3.0 to 0.6.1. The number aligns the mountain engine with coastal core 0.6.1 guarantees; it does not indicate calibration.

**Missing data = UNKNOWN, never 0**

- Foehn without a profile, a forecast for the pair or common hours → `estado: UNKNOWN` and `horas: null` (previously “0 h”, read as “no foehn”). Hours are paired by UTC instant (Open-Meteo and MET Norway), and the signal from any model counts, not just the first (`por_modelo`).
- Point “now” values (T, Td, Tw, wind) → `null` if the series does not cover the current hour within ±90 min, instead of using another hour's value.
- Grid: a 3-hour accumulation with any gap → `null`, not a sum treating gaps as zero.
- `core.fuentes_edad_min`: age of data served by each cached source.

**Mountain physics**

- Profile with model surface: pressure levels below ground are removed (e.g. 925 hPa below Cerdanya), and the 2 m level is added at surface pressure.
- Warm layer over subzero air at the bottom (cold pool): `capa_calida` (base, top, maximum T, valley-floor T) and `riesgo_engelante` if precipitation occurs. In that case no snow levels are given; previously the upper-layer freezing level hid subzero valley air.
- Meta-analysis: psychrometric wet bulb at each station's pressure (previously Stull at 1013 hPa, with deviations of tenths exactly at the phase threshold). The `wet_bulb_le0` fraction counts only precipitating members: a cold dry day no longer produces 1.0. The solid-phase threshold uses the same 0.7 °C as the 0–72 h engine.
- Observed inversion: asserted only with ≥300 m elevation difference and slope greater than twice its standard error; otherwise `concluyente: false` and the view does not draw the line.

**Unchanged:** the phase threshold remains an uncalibrated hypothesis; melting cooling is not modelled; inversion still mixes basins; southern foehn is not evaluated; the regional engine (`zone_engine.py`) still uses Stull.

### Independent confirmation for alarm and explicit Z–R (#17)

- No isolated observation yields `alarm`: each observed channel contributes at most `alert` to fusion. Red is reached only by independent confirmation (different group, root and family, with a local observation), by the high-resolution gate or the official-warning floor, which does not change. Reasons state when the ceiling applies.
- The radar QPE threshold is evaluated only with `CFG["radar_threshold_zr"]` (Marshall–Palmer, consistent with 45 dBZ). The “tropical” relation triggered `alert` near 40 dBZ; it is now shown only as a diagnostic.
- Lightning-channel tests: levels by count, distance, locality and activity jump.

### Family coverage and uniform freshness (#16)

- `fuse()` requires at least one live observed rain-family channel: if only wind and sea are live it declares insufficient coverage, marks rain `UNKNOWN` and does not downgrade.
- Every channel records its newest data time (`data_time`). Without a time, older than `CFG["channel_max_age_min"]`, or dated in the future, it becomes `UNKNOWN` before fusion. The official axis does not change.
- Radar with the same echo-bearing image in every frame → frozen, `UNKNOWN`. Identical empty frames (clear sky) remain valid.
- Models and waves with all values `None` → `UNKNOWN`; gaps no longer count as 0 mm.
- `core.json`, the public API and Portinatx view show each channel's data age.
- Initial age limits are uncalibrated; review with the forecast archive (#7).

### Source catalogue and provenance-labelled knowledge

- New `src/knowledge_base.py` (stdlib): source catalogue with licence/verification, priors marked HYPOTHESIS, threshold provenance (`THRESHOLD_PROVENANCE`; Meteoalerta Annex 1 = `None`, no invented values), and validated JSON sidecar reading.
- New `contexto` source (`kind="context"`): UNKNOWN without a valid sidecar; it does not enter fusion or change levels. The backend does not count it as a usable coastal source.
- Pyrenees: `snow_frac` phase ramp changes from 0.5 °C to 0.7 °C wet bulb (Catalan literature, not locally calibrated), and `profile_diag` adds `tw07_m`. Heuristic snowflake/settling/accumulation levels do not change.
- `docs/CATALOGO-FUENTES.en.md`. No real sidecar, no connectors tested live. No version was changed.

# Release 0.6.0 — Shared regional core (11 November 2026)

- Portinatx and the Pyrenees share configurable packages, forecasts, ensembles, RainViewer radar, Meteoalarm area warnings and nearby METAR observations. The Pyrenees exclude marine data.
- Offline HTML report, hash archive, query comparison and application/profile/package downloads from Pages. Specialised territorial interfaces remain available.
- Local forensic verification of frozen forecasts against reviewed measurements: time and space gates, compatible units and windows, duplicates, episode errors, common baseline and Brier. Traceable JSON and HTML with exclusions; no automatic recalibration.
- Full coverage required for daily accumulations and per-metric support; public backend packages identified by full manifest while retaining privacy projection and same-snapshot web loading.
- Deployment requires a useful forecast at each point; failed supplementary sources are shown as unknown. No test data or private forensic observations are published.
- Local validation with test responses and real browser. Live providers were not verified from the development environment due to network restrictions. Actions execution and Pages deployment are verified separately; Render requires its own deployment.

## 13 November 2026 — Engineering-led atmospheric parity

- Pure `atmospheric_core` used by Portinatx, the Pyrenees and the downloadable `atmosphere` module; the same profile yields the same levels, indices, wet bulb and shear.
- Levels below terrain and fields with unknown units are excluded. Actual surface pressure is used for thermodynamics; shear heights are above terrain. Pa/s is not converted to m/s by reversing its sign. ICC requires a verified vertical convention and every component; the web laboratory preserves the same restrictions.
- The coastal connector preserves elevation and neighbour context. Spatial derivatives require compatible geometry and times and use the returned cell separation; they are not invented without evidence. Froude has no default obstacle height.
- Both templates include `atmosphere`; custom zones can download it separately. ZIP, hashes, report and portable executable support the module; current readers support 512 entries while maintaining size limits.
- Local validation: 357 integration tests with mandatory browser execution, weather self-tests, Node suites, Ruff and SHA-256 integrity. Synthetic profiles do not establish calibration or live provider availability.
- Agency Agents Backend, Geospatial and Quality contributed review and initial code; parallel execution reached its limit. The coordinator completed the work following the Backend and Frontend Engineering profiles. See [algorithm parity: scope and evidence](PARIDAD-ALGORITMOS.en.md) for status and outstanding work.

# Release 0.5.1 — integration and security corrections

- Fixed reading of `X-Meteo-Freshness` using `Access-Control-Expose-Headers`.
- Added `X-Meteo-Snapshot` and verification that each screen uses one data generation, with complete static fallback.
- Replaced indiscriminate public `core` copying with an explicit projection of allowed fields.
- Fixed local server JS assets and `.pyz` packaging.
- Unified version across integration engines, portal, manifest, release and documentation.
- Regenerated SHA-256 table with mandatory CI verification.
- Render Free deployed as an experimental service without disk: forensic history is temporary, not durable.
- Validation extended to Python 3.10/3.11 and bridge Node tests. Weather providers still need field verification.

## Historical — Release 0.4.0

The following section describes **the historical state of the 0.4.0 merger**, before GitHub Pages and Render Free backend deployment. It does not describe current operational status.

---

# Release 0.4.0 — Portinatx + Pyrenees merger

Date: 10 November 2026.

## Integration completed

- Preserved coastal engine **0.6.1** over the older 0.6.0 attachment: it contains CET/CEST fixes and warning rules.
- Retained Pyrenees engine **0.3.0** with DEM, 0–72 h physical model and 15-day module.
- Added the **Portinatx interface** absent from repository release 0.3.0.
- New `src/nowcast.py` with common export and server: `/`, `/portinatx/`, `/pirineo/`.
- Statuses, alerts, caches and cadences isolated between domains. The risk of mixing Ibiza convective rain and mountain snow is not accepted.
- New `scripts/build_site.py` with strict validation of both domains and data age before changing `site/`.
- Unified launchers and `.pyz` application; tools in `src/portinatx_degen.py` and `src/pirineo.py` retained for advanced access.
- The DANA sequence is preserved as history in the local delivery package; the public repository contains only a summary without private household details. The later forensic report takes priority when interpreting wave bias.
- Added integration, route security, offline output, freshness and packaging tests in CI. No hosting connection or deployment workflow at that historical point.

## Not promised

- A passing synthetic test is not live meteorological validation.
- This release does not contain multi-winter seasonal snow calibration.
- The system does not guarantee availability of AROME/ICON/ECMWF or any provider at query time.
- The version is ready to deploy **after** connecting a hosting provider and persistent collection process.

See [Unified architecture](ARQUITECTURA-UNIFICADA.en.md) for decisions and limitations.
