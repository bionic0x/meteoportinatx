# 0.7.3 · Protocolo de aceptación / Acceptance protocol

Corte de preparación: 2026-12-21. No declara una release. La versión de trabajo es 0.7.3-dev; última publicación estable v0.7.2. / Preparation checkpoint, not a release declaration. Working version 0.7.3-dev; last published stable v0.7.2.

| Gate | Evidence at this checkpoint |
|---|---|
| Development integration | #702, commit b71423eff99b5c4a45cbea50a092b46ae9a2b631 |
| Development CI | [50759489935](https://github.com/bionic0x/meteoportinatx/actions/runs/50759489935) SUCCESS |
| Development Pages | [50759489710](https://github.com/bionic0x/meteoportinatx/actions/runs/50759489710) SUCCESS |
| Development Render | dep-dcke7jks728c73b4hkp0 LIVE, same development SHA |
| Backend contract | [50759489940](https://github.com/bionic0x/meteoportinatx/actions/runs/50759489940) attempt 1 failed, attempt 2 SUCCESS; no exact manifest assertion |
| A1/SAT catalogue | #704 integrated at e992d6e3726830ddd520668da5f593820b8da045; combined CI 50760861378 SUCCESS |
| DANA | #691 reconciled after concurrent changes; contract tests PASS, real manual checkpoint NOT_EXECUTED |
| Fixed-inventory A1 | First restore run 50742555555, 253 files, 5 audit packages, digest 5cbef1d943426fb12d7ee794637b81a4c6ee9a9fca68e735f78fb3b8d9030633; repeat no earlier than 2026-12-22T06:25:53.638934Z |
| NEXUS observation gate | Frozen RC4 receipt 50512711271, manifest f8fd91f5311048abdd3d4ad757005c9ee34f03f669c749ee367790c00aa8edc1, seal 7430befee5cc4e8fb931e390901021380e695f5566d19d5a8b2676f1689351c5. 92 raw/fixed baseline windows from AROME, zero valid vertical candidates in the original seal. Earliest possible full-hour mature observation after 2026-12-21 18:00 UTC. No M2 score on absent vertical support. |

## Cierre de candidato / Candidate freeze

1. Close or explicitly defer integration PRs; preserve exact original evidence and failed attempts.
2. On an isolated reviewed candidate branch prepare stable PRODUCT_VERSION, LAST_RELEASE and RELEASE_STATUS metadata consistently, including generated ES/EN STATUS, footer and immutable previous v0.7.2 publication record. Do not copy deployment evidence to the new candidate.
3. After integration freeze one full main SHA; require its CI and Pages push run to succeed. Render must deploy exactly that SHA. Compare live health, backend contract, Pages source manifest and independently reconstructed source list, both core domains and freshness. A successful ancestry check or a provider deployment record alone is insufficient.
4. Use the existing [prepublication gate](RELEASE-PREFLIGHT.md) on the exact stable candidate, absent tag and matching run identities. Its stable-version check deliberately rejects a -dev checkout. A separate postpublication audit applies to existing tags, not this new candidate.
5. Owner publication authorization is separate. No tag creation by the preflight. Existing v0.7.2 and earlier tags stay immutable.

## Puertas científicas / Scientific gates

- Observation matching must use independent forecast time witness, exact instrument identity, complete validated XEMA half-hours, UTC interval support, 48 h maturity and common raw/fixed/vertical support. Report each method coverage and MAE/bias/RMSE separately. Zero vertical support means UNKNOWN. Pressure reference must be verified before observed Tw scoring.
- Same A1 fixed digest must be restored in a fresh runner at least 24 h after the initial readback. This is a fixed audit batch, not the entire growing A1 inventory. No claim of campaign receipt, global archive durability or official ledger calibration. Proposed workflow is read-only on Drive, weekly Tuesday 07:10 UTC or manual, trusted main and existing GDRIVE_ARCHIVE opt-in required. It is not active while its PR is open.
- Actual LI/FCI DANA replay must retain four civil-day support intervals, original coverage, deduplication and missing values; contract CI is not evidence of provider access.
- Keep operational_release_ready, scientific_skill_calibrated and forensic_state_durable false until their separate acceptance gates are independently established.

NO GO for stable publication until the software gates and owner authorization are met; NO GO operational and predictive until independent scientific/forensic evidence.
