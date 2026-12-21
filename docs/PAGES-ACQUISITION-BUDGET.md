# Mountain acquisition timing candidate

Opt-in in the experimental Pages staging job only. Source scopes are timed with monotonic clock and append START/END immediately. Reviewed model identifiers only; never log URLs, query values, payloads, exception text or secrets. A missing END remains UNKNOWN_INTERRUPTED. A result beyond its scope deadline is rejected; existing cache and UNKNOWN logic apply. urllib socket timeout is clipped to remaining scope/global budget. This is cooperative: DNS, body streaming, uninstrumented calls and CPU processing may outlast a local deadline, and a caught exception can delay return. A separate GNU timeout 14 minutes plus 10 seconds kill grace bounds the whole export on the Linux runner, below the existing 16-minute Actions step. Process budget 780 s. No model product/weight changes. Opt-in source limits are experimental and require real run evaluation; not a hard preemption guarantee per provider. The previous complete publication remains untouched if acquisition fails. Cross-run reuse is not enabled. 

## Optional same-commit reuse

Disabled unless PAGES_VERIFIED_SNAPSHOT_REUSE=activo, and only after GNU timeout exit 124 of the mountain export. Never on a validation, permission, integrity, or cancellation error. A previous exact-commit main run (max ten candidates) must have a successful staging job and exact attempt artifact, verified GitHub metadata and outer ZIP SHA-256, full inner inventory and original issue timestamps under four hours at restore. No new acquisition, no clock reset, no reuse of other commits or private state. A derived publication-reuse.json records original times, expiry, run and artifact identities and refreshed=false. A missing candidate fails closed. This is a draft and has not been activated. A successful fallback deployment still does not make the failed acquisition successful.

## Independent timing witness (PR #787)

Frozen diagnostic HEAD `124d992c56cff2ec957bdf6f5e20376dd14fd37f`, run [50850170732](https://github.com/bionic0x/meteoportinatx/actions/runs/50850170732), artifact `17461152853`, 6395 bytes, SHA-256 `303e0d46ff9261268a388dd13ce90a85223abe2482c986913bf6cbae75029ed9`. Downloaded original ZIP; matching digest and CRC for all three members (`summary.json`, `status.json`, `timing.jsonl`). Status: exit_code=0, credentials_used=false, published=false, zero unfinished spans. Preserve original branch and receipt; durable Drive copy not yet verified.

| Diagnostic scope | Elapsed s | Calls / errors |
|---|---:|---|
| Total cold public-only Pirineo build | 107.770 | 1 / 0 |
| Atmosphere detail | 40.706 | 1 / 0 |
| DEM | 18.929 | 1 / 0 |
| Meteociel | 16.847 | 1 / 0 |
| 15-day meta | 7.802 | 1 / 0 |
| CNP | 6.693 | 1 / 0 |
| Open-Meteo header spans | 41.905 | 19 / 1 |
| Open-Meteo full HTTP spans | 43.570 | 13 / 0 |

Longest Open-Meteo header span 30.086 s; longest full HTTP span 36.477 s. Nested spans overlap, not additive. This witness cannot reproduce authenticated production or prove resolution of the original timeout. Keep original one-shot workflow isolated; reuse this evidence for choosing budgets, preserve source support and fail-closed freshness. Production acceptance still requires real consecutive deployments and #248/#256 gates. No activation or provider-weight change.
