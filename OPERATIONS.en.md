# MeteoPortinatx · Operational evidence and roadmap

[Español](OPERATIONS.md) · **English** · [README](README.en.md) · [Science](SCIENCE.en.md)

The generated [STATUS.en.md](STATUS.en.md) is the authoritative *metadata view*, not a live check. It is rendered from `RELEASE_STATUS.json` by `scripts/generate_status.py`; do not edit it manually. This companion document retains dated operational evidence and acceptance gates separately, without changing release metadata or claiming live availability.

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


## Additional code baseline · 20 December 2026

At [21527d8](https://github.com/bionic0x/meteoportinatx/commit/21527d8f4ef98b055e0a03e600ddd9c789dfe139), MTG-LI [#652](https://github.com/bionic0x/meteoportinatx/pull/652) is merged into main; FCI [#654](https://github.com/bionic0x/meteoportinatx/pull/654) remains open at this cutoff. CI [50645647552](https://github.com/bionic0x/meteoportinatx/actions/runs/50645647552) and Pages [50645647574](https://github.com/bionic0x/meteoportinatx/actions/runs/50645647574) were not complete at review. Historical deployment parity is not transferred. The [v0.7.1 tag](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.1) was the last verified tag at this cutoff; the v0.7.2 tag was not found. The [research branch](https://github.com/bionic0x/meteoportinatx/tree/release/0.8.0-dev) remains separate. No operational or predictive promotion.

## Publication reconciliation · 21 December 2026

[GitHub v0.7.2 release](https://github.com/bionic0x/meteoportinatx/releases/tag/v0.7.2) (ID 490503462, published 20 Dec at 23:26:54 UTC) points to [ad1fc10](https://github.com/bionic0x/meteoportinatx/commit/ad1fc1009f1561ef16279a3200d123de96227e20). Exact [CI 50694502735](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502735) PASS. [Pages 50694502731](https://github.com/bionic0x/meteoportinatx/actions/runs/50694502731) was running at this check. Render API reported deploy dep-dck6bnrtqb8s7380n37g live for the same tagged SHA, finished 23:34:26 UTC. This is deployment metadata, not an independent public-origin probe or a freshness measurement. No exact three-receipt acceptance established. The prepublication gate requires an absent tag and must not be re-used as postpublication acceptance. Retain the immutable tag and audit the published SHA independently. Operational, scientific and recurrent-restore gates remain open.

Documentation automation [#678](https://github.com/bionic0x/meteoportinatx/pull/678) merged at [5ac4dab](https://github.com/bionic0x/meteoportinatx/commit/5ac4dab731776eaa251516f468f11a23010d0c15), after the tagged release. Its new CI/Pages are separate from the tag's evidence. [#658](https://github.com/bionic0x/meteoportinatx/pull/658) NEXUS remains a separate draft, now retargeted to main.

## Maturity matrix

[Generated scientific catalogue and maturity](docs/CATALOG.en.md) separates stage, evidence types and the next acceptance gate. The catalogue is a dated editorial snapshot, not a live check or automatic scientific promotion.

## Priorities and acceptance gates

| Priority | Next gate |
|---|---|
| P0 · 0.7.2 | Independent postpublication exact-SHA acceptance under [#500](https://github.com/bionic0x/meteoportinatx/issues/500); distinguish software release from operational GO. |
| P0 · Continuity | Restore AROME from Drive on a clean runner (#663); complete recurrence and restoration of the applicable archive (#257), check Pages/Render and candidate manifest. |
| P0 · RC4 / H10.6 | Recover mature QC observations with independent time witnesses; compare M0–M3 and H9/H10 on common support; resolve pressure and vertical coverage (#399, #261, #480). |
| P0 · Security | Preserve protections, least privilege, originals and failed receipts; complete audit #259. |
| P1 · 0.7.3 | Reconcile NEXUS after publishing 0.7.2 (#658), with exact CI and no implicit weight changes. |
| P1 · 0.8.0 | #501: spatial support, independent validation and recurrent restoration; H11/WFJ: temporal/spatial convergence, SSA/LWC hydraulics, surface temperature, albedo, SWE and drainage. |
| P1 · Satellite and marine | Validate authorized LI/FCI/VIIRS and marine acquisition, provenance, coverage, units, latency, archive and recovery; DANA replay without retrospectively constructing prospective forecasts. |

The public NWP archive preserves responses and derivatives without overwriting; it is not private storage. The optional `METEO_BACKEND_URL` bridge requires coherent snapshot fallback. Continuous monitoring and alert delivery are not guaranteed.
