# ALP RC4 · frozen station pilot and acquisition isolation

Independent download and audit 19 December 2026:
[run 50495946658](https://github.com/bionic0x/meteoportinatx/actions/runs/50495946658),
artifact 17313290708, ZIP 92127 bytes, SHA-256
622fef0e79c65fb56b1129e7e2c320c8e3400b77a3825440ec9218283dad5032.
CRC verified, exact 17 entries, forecast receipt SHA-256
2e714da36fc2b0afdbd573c84b8857307bcc2ffeee7fd4ec27ac677fd7365fbc;
8/8 forecast response and 2/2 metadata hashes independently match.
The 4 XEMA station responses concatenate exactly to measurements.json.
Metadata confirms T32 degrees Celsius, RH33 percent, P34 hPa only;
reference pressure still unverified.

Cycle 19 Dec IFS025 06Z, ICON 09Z (requested, not provider-attested).
GFS025 metadata failed URLError, no data, no specific cause established.
Capture completed successfully and artifact finalized at 14:01:12Z,
before first forecast interval 15:00Z. This is GitHub provenance,
not independent time or source attestation. Do not equate archive
availability with skill. No AROME in this legacy pilot.

| Instrument | IFS all 3 T variants | ICON all 3 T variants |
|---|---:|---:|
| DP Das | 0/71 | 0/24 |
| Z3 Malniu | 71/71 | 0/24 |
| Z9 Cadi Nord | 71/71 | 24/24 |
| ZD Tosa d'Alp | 0/71 | 24/24 |

First interval 19 Dec 15–16Z reaches 48h maturity on 21 Dec 16Z.
XEMA snapshot before capture: 2988 rows, 27 T and 2961 missing QC,
zero V, 472 MISSING_VALID_T, 192 NOT_MATURE in job output, zero pairs.
No new observations can be inferred from this historical snapshot.
No calibrated scores. The raw forecast-side Tw fields remain separate
from blocked observed Tw scoring (#397). Verify historical station
metadata, future observation QC, exact source semantics and geometry
before matching.

The prior workflow made real source requests on same-repository PRs,
including a PR intended to change only the pressure gate. Existing code
implies 11 NWP attempts (3 metadata, 8 profile) and 5 XEMA attempts,
not a measured HTTP count or billing quantity. This turn only read
existing GitHub evidence, no additional meteorological acquisition.

Isolation: PR now runs offline tests only; legacy acquisition is
restricted to explicit manual main dispatch with confirm_legacy_capture
(default false). Only explicit main dispatches share the station-aligned concurrency group; all other runs have independent run_id groups, preventing offline PR tests from evicting pending main acquisitions.
No new schedule or credentials. Prefer unified private capture #399;
do not run both. This guard takes effect only after integration.
The existing legacy manual path still publishes an Actions artifact;
the present change is not a license or publication-policy certification.
Existing source evidence is pinned for the private preservation
workflow; real Drive readback still required. Do not modify the ZIP
or backdate a new forecast. No automatic release.
