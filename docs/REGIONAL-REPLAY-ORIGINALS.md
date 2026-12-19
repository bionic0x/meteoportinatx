# Regional replay originals — #319 consolidation gate

Exact 14 fixed run-ID dependencies enumerated on 19 December 2026
from all 32 regional workflows at 28d42015. Total 295979559 bytes.
The Python registry preserves original ZIP bytes and API SHA-256,
not a new reconstruction. Eight expire 2 January, two 18 January,
four 19 March 2027. Order by expiry, then size. Existing prospective
archive path is reused with its 42-file/1340-record verification.
No meteorological requests, no recurring schedule, no new permissions
or storage subscription. Keep 1 GB existing archive safety reserve.
Only trusted main push on registry/workflow change or manual dispatch
with existing opt-in can write; PR tests use local synthetic ZIPs.
Do not consider the regional system reproducible until all registered remote
readbacks and an independent restore pass, then migrate consumers away
from fixed Actions run-ID downloads. This is preservation only, not
scientific scoring, forecast publication or a release.

## Expanded dependency inventory (19 December 2026)

The original 14 are readback-verified in trusted main run 50503993111.
Reaudit of #319 head 93d6d98d identified four new fixed dependencies:
SMA verification plan (17314292965), SMA campaign (17315576745),
GEFS vertical evidence (17315652998), snowmaking wind (17316547720).
All four expire 19 March 2027; combined 491358 bytes. New inventory:
18 originals, 296470917 bytes. Additional readback and independent
restore still required. Preserve exact original ZIPs, not regenerated
outputs. No new acquisition or migration of consumers in this change.

## Directional exposure · 19 December 2026

Run 50510865336 confirmed private readback for all 18 preceding ZIPs.
The workflow inventory at #319 commit 02c75e0b also references run
50505763745. Its regional-directional-sx archive (17316159319, 297103
bytes) passed independent SHA-256 and ZIP CRC checks. This brings the
inventory to 19 originals and 296768020 bytes. The new remote copy must
pass readback on main. Consumer migration remains separate.
