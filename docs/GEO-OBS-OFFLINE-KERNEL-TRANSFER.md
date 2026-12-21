# Shared ALP / MEDSEA offline kernel transfer (research only)

Original native HEAD e35bd8299e2391dbf812fa37af75b81492b151ec; experimental base a710b2c1ac4237e7026c174ea218719f1e4f1331. All five modules plus two tests are copied as exact existing Git blobs, not reimplemented. Verified the same ALP blob in #828 (3528fbff) and four MEDSEA blobs plus two test files in #835 (72c4ff56). #621 is the single existing release-target bridge, to avoid duplicating code in native candidates or moving their protected workflow triggers. #827/#835/#828 retain native bases and original evidence. No native workflow, raw observations, secrets, new provider call or production promotion. New synthetic job extends existing #621 workflow using the exact public GSW 3.6.20 wheel hash from #827, explicit no-skip check for provenance/layers and original CLI self-tests. Scientific package versions other than GSW are pinned but transitive dependencies are not hash locked; this is a candidate, not full supply-chain certification. Review immutable-byte reopening in vertical-support/gradients (current originals verify paths then reopen), native salinity/cycle/time support and real independent replays before acceptance. No claim of physical truth or calibration. #612 postmerge gate remains separate.

| Original path | Git blob SHA |
|---|---|
| scripts/alp_xema_causal_support.py | 84bef1adfc47b3159a3ce88c5615b5b81d85f34b |
| scripts/geo_obs_72_pair_provenance.py | ae39aa4e5af11fd54def84797caedc127f0efd2d |
| scripts/geo_obs_73_medsea_layers.py | 9dfbaa9e29a9864f577aa41291d9f66ff5f8ce4d |
| scripts/geo_obs_75_medsea_vertical_support.py | 16270b638070f2aa7c95f10b5c64c3828dd98189 |
| scripts/geo_obs_76_medsea_gradients.py | 939db549efc7d52701f84850bc3bb83f6de5661b |
| tests/test_geo_obs_pair_provenance.py | d50e48c8d0ab0e19753070dec50e38eb517e4329 |
| tests/test_geo_obs_medsea_layers.py | 665a738c1c4a5c3eaa265d1ae96d968cb8d261bf |

## Immutable-byte hardening

The release candidate reads each bounded input once using the existing provenance verifier. Provenance, vertical-support and gradient calculations open in-memory HDF5 snapshots, not mutable paths. Layers reuse the same temperature/salinity bytes for audit and decoding and a single MLD snapshot for diagnostics/metadata. Added regression replaces all three on-disk files immediately after verification, requires unchanged gradient output and exactly three reads, then rejects the replaced sources on a fresh replay. Original native blobs and prior receipts remain unchanged. This hardening is not a real-data replay or validation of provider semantics. The independent native #827 and #835 downstream replays still need their own snapshot adoption before integration.

## Downstream consolidation, after #830

Reconciled with experimental base 9048f823770736468ba971145f29073a72f75480. Added exact corrected native #827 and #835 kernel blobs (no native workflows):

- `scripts/geo_obs_77_medsea_teos10_terms.py`: `452a983211dcb02c0e873a30db0f8cb4eed45c2e`, source commit `9007b26473171ea9d62dff87933426216037105c`.
- `scripts/geo_obs_78_medsea_storage.py`: `9beda395c3338104c0f79d8216331c4f511ab51d`, source commit `d278f004246b765a6b9dd896d7495f85cfae35e2`.

Existing #621 offline job now runs both original CLI self-tests plus two separate end-to-end synthetic path-replacement tests for N² decomposition and thermal storage. Their numerical output must remain exactly identical, reads must equal input count, and a fresh replay of replaced bytes must fail closed. No skipped tests permitted in the dedicated job. No claim of actual oceanographic replay, verified cycle, thermal flux closure or physical calibration. #827 and #835 retained until acceptance, exact receipt retention and native scope review. No raw data, provider calls, protected workflow migration or deployment.
