# ALP RC4 · offline unified acquisition plan

Part of #399; no network or activation. The exact request plan is a
separate pure module and does not change the existing capturer or
workflow. Run locally:
```sh
python scripts/alp_rc4_request_plan.py
python scripts/alp_rc4_request_plan.py --scope regional-gfs --budget 15
python scripts/alp_rc4_request_plan.py --scope unified --budget 23
```

| Scope | Models and instruments | Profiles | Metadata | Max attempts |
|---|---|---:|---:|---:|
| regional (default) | ICON/AROME × DP,Z3,Z9 | 6 | 4 | 10 |
| regional-gfs | ICON/AROME/GFS025 × DP,Z3,Z9 | 9 | 6 | 15 |
| unified | IFS025/GFS025/ICON × DP,Z3,Z9,ZD; AROME × DP,Z3,Z9 | 15 | 8 | 23 |

No duplicated model/coordinate identities, metadata before/after each
model, explicit-cycle selection, native profile and both wind fields
in the same response, UTC, nominal 2m above measured station ground
for RC4 evaluation. No interpolation or calibration in the planner.
An enlarged budget must exactly match the requested scope; an offline
plan is not consent to execute. The plan includes a deterministic
SHA-256 of the canonical JSON before the digest field is added.
This is the maximum number of application attempts, not the provider's
weighted API quota. The requested three-day horizon and additional
fields may not be available in the actual endpoint. No claims of
coverage, costs, or skill. Future integration must preserve the existing
429 stop, raw readback, provenance and no-observed-Tw gate, and include
#405/#406/#409 after CI. Do not execute both legacy and unified pilots.


## Capture wiring

The station capture now uses this plan for model groups, metadata
components, exact profile URLs, target height and attempt cap. It
archives the full plan (including its digest) and attempted URL/name
inventory, not an assumption that all requests succeeded. New capture
derivations use the nominal station elevation +2 m; the legacy
summarize helper default remains station ground for reproducing prior
receipts. The offline adapter verifies new plan scope and station
height before rederivation, and accepts IFS025 for the expanded scope.
Old manifest schema remains readable.

Existing manual workflow continues to expose only regional/default 10
and optional GFS 15. Expanded mode is a separate explicit CLI option
`--capture-private --unified --budget 23`; no workflow dispatch input
or automatic acquisition has been added. Do not execute until the
legacy acquisition guard #405 is integrated and the operator approves
the expanded scope. No new provider requests in CI: synthetic tests
verify all 23 URL identities, explicit budget and global stop on 429.
No certification of live endpoint compatibility, weighted quota or
instrument height. No change to pressure gate or operational status.
