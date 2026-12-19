# ALP RC4 · private station profile adapter

Part of #399. After #389 integration, reuse its exact immutable manifest,
readback receipt and original model response objects. No additional NWP
request. The pure adapter verifies both supplied SHA-256 values, raw
inventory, per-model cycle metadata, capture/readback chronology,
station identity and returned grid, then invokes the existing RC4 derive
function. Emits only temperature candidates raw/fixed/vertical at nominal
station ground plus 2 m. Preserve original #389 derivations unchanged.
Candidate intervals must begin strictly after local archive readback.
No external timestamp attestation, station-height certification, observed
Tw, matching or skill claims. The caller must independently verify actual
workflow completion and receipt provenance before any prospective score.
The private pilot has not yet been executed: tests use synthetic data.
No activation, workflow or quota change. Further work: unified acquisition
matrix and same-payload wind; coordinate with #405 before any live run.
