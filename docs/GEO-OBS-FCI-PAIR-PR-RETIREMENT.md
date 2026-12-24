# FCI historical authenticated PR workflow retirement

Issue #259; research branch only. Retire the three secret-bearing one-shot PR workflow definitions; preserve their immutable historical Git blobs, Actions runs, acquisition scripts, offline tests, and existing private receipts. No new authenticated acquisition or private readback is authorized by this change; no evidence or source archive is deleted.

| Historical workflow | Blob at c4ff5fbdd535c8b2dba71d2dea3e9079add1c18a |
|---|---|
| geo-obs-fci-local-reader-check.yml | 780c9998e56494ee35c9fb1793a9366fcc5c630e |
| geo-obs-fci-pair-preflight-trial.yml | ef6e3991f96e8f51f4ea62ff103f70b9bfeeadc3 |
| geo-obs-fci-pair-trial.yml | 722ec5144bdff376fb8360ccd28b5bf4baf66a90 |

Prior failed acquisition runs 50859651467 and 50860713166 remain historical evidence, not successful pairs. Restore existing receipts separately; do not infer real geometry, availability or motion from offline CI. Future authenticated work requires an explicitly authorized protected main dispatch/schedule, reviewed exact source and bounded acquisition, not a PR event. No main, credential, protection, deployment or provider-quota changes.
