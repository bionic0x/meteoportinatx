# Secret-reference review and third pin batch, 20 December 2026

Exact baseline 1fb0d447acbc7b88a29208714fb0463aa4425f92, inventory artifact 17370490990, ZIP SHA256 73cf9ea250e1b7e42c061f5192490a645f2ebe25af6c7419c3ffb4222eb54516, independent CRC verified. All 44 flagged jobs reviewed against actual YAML: job and step guards, not secret values or external administrative settings.

- 42 jobs exclude ordinary pull_request in the secret-bearing job (main dispatch/push/schedule, dependent successful main job, or the three individually reviewed upstream-main workflow_run guards). One of these, regional-grid-prospective-preserve, has main + dispatch + archive flag but no explicit repository check. These are syntactic conditions only, not a protected trust boundary.
- backend-parity: PR job can run but secret usage is a boolean configuration check guarded on main, no key material exposed.
- temporadas-aemet: same-repository PR runs actual AEMET acquisition with secret. Split into credential-free offline PR regression and explicit manual main capture. Preserve script, data, authorizations, actual AEMET secret and artifact contract; no new capture.
- No environment declared in the 44 reviewed jobs; repository protection remains absent. No administrative mutation or claim of exploit. Future independent credential/environment review remains required.

Third scoped pin batch: eight inspected ALP benchmark/test-only workflows plus AEMET workflow; 25 mutable action references pinned to the same official commits as previous batches (AEMET new offline steps included). Existing ALP nonpersistent checkouts retained. Exact public origin probe against base SHA on this PR is diagnostic; no change to smoke logic. Batch 2 #645 separate, no overlap. CNP permission/attribution, PORTUS hold, originals, quotas and recurring schedules preserved.
