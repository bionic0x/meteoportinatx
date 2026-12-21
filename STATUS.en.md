# MeteoPortinatx · STATUS

[Español](STATUS.md) · **English**

> Generated from `RELEASE_STATUS.json`. Not a live check. Regeneration does not change evidence cutoffs.

## Code and release

| Field | Value |
|---|---|
| Working version | `0.7.3-dev` |
| Last declared release | `0.7.2` |
| Last published release according to metadata | `0.7.2` |
| Published tag | `v0.7.2` |
| Tagged commit | `ad1fc1009f1561ef16279a3200d123de96227e20` |
| Published (UTC) | `2026-12-20T23:26:54Z` |
| Independent exact acceptance | Not established |
| Operational readiness | NO GO / not established |
| Scientific validation | Not established |
| Durable forensic disk | Not established |

## Components

| Component | Code version |
|---|---|
| pirineo_core | `0.7.3-dev` |
| pirineo_extended | `0.7.3-dev` |
| portinatx_core | `0.7.3-dev` |
| public_api | `0.7.3-dev` |
| regional_engine | `0.7.3-dev` |
| unified_application | `0.7.3-dev` |

## Last recorded measurements (historical)

Metadata cutoff: `2026-12-19T17:22:42Z`. Does not imply current freshness, parity or availability.

| Origin | Observed commit | Recorded status |
|---|---|
| pages | `a78fc922a7e97dfa4947254260017523edc813ff` | success |
| render | `3aa1717cefc47eb6ffd7865dd72b3d6542001ef8` | live, version and backend commit parity passed. Independent Pirineo probe verified 5 parts per origin and 8 models per origin at 16:46:41Z. |

## Promotion criteria

See [0.7.0 criteria](docs/ACEPTACION-0.7.0.md) and [gate #500](https://github.com/bionic0x/meteoportinatx/issues/500). A working version does not declare a release or establish predictive skill.

Regenerate: `python scripts/generate_status.py --write`. Verify: `python scripts/generate_status.py --check`.
