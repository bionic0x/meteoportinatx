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
