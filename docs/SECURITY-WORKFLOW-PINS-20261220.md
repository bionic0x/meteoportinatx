# Workflow hardening batch 2026-12-20

Inventory: 215 workflows / 298 jobs, artifact 17368447988, ZIP SHA256 cd66fc81519ec0c927d770f1eba42a1175cfd01700fb3bd6fc7c2771443afffb (independent CRC and SHA). 841 mutable action references, 40 default checkout credential flags, 44 secret-reference flags across PR-triggered workflow jobs. All 44 have syntactic job guards in this inventory; not proof of effective authorization. No values accessed or logged.

Three workflow_run paths reviewed: alp-h10-ifs72-precipitation-snow, alp-h10-ifs72-private-coupled-replay, alp-ifs72-precipitation-partition. Their private jobs require upstream success, main, same repository and push or workflow_dispatch; checkout is pinned to upstream SHA with persist-credentials false. Conditions preserved. main administrative protection remains absent; guard is not an independent authorization boundary. backend-parity exposes only boolean AEMET configured on main; no secret values.

First controlled pinning batch: 13 workflows; 46 action reference occurrences replaced, plus 2 explicit checkout persist-credentials false in read-only unified CI. Official action tag refs read directly 2026-12-20 from the respective GitHub repositories:

- actions/checkout@v4 → actions/checkout@11d5960a326750d5838078e36cf38b85af677262
- actions/setup-python@v5 → actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065
- actions/setup-node@v4 → actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020
- actions/upload-artifact@v4 → actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
- actions/download-artifact@v4 → actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093

No bulk change of remaining workflows: path-triggered acquisitions and write workflows require individual review. Preserve CNP attribution and authorization, PORTUS hold, credentials, archival schedules and originals. Initial AROME acquisition already verified; future probe runs on PR are offline contracts, capture requires manual main dispatch. No administrative settings or secrets changed.
