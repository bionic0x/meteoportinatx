# RC3 — private operation and observation acquisition

RC2 final head 79f5c037cfb36fd0eefeb4f6ddd23116e960a3df: 14/14 CI passed.
The repo is public. Do not upload private raw objects or credentials to it.
A private Drive folder was created via connector but direct binary transfer
between GitHub and Drive failed. Existing private library backups remain.
The existing OAuth backend uses the configured GDRIVE_FOLDER_ID (not
necessarily the newly created connector folder). No secret inspection
or change. No paid resources or public release.

alp_operate.py uses existing archive_store backend. Seed the original
RC1 inner preview and terrain ZIP from ALP-RC2-seed.zip on a local machine:
    python scripts/alp_operate.py --backend gdrive bootstrap --base ALP-preview.zip --terrain alp-terrain.zip
After OAuth setup (docs/DATA-PERSIST.md) and verified readback:
    python scripts/alp_operate.py --backend gdrive run --out exported
Every object is uploaded by digest and downloaded to verify; manifest
last, independent restoration, quota gate 1 GB. No overwrite or deletion.
The scheduled workflow is gated on main + ALP_ARCHIVE=activo +
GDRIVE_ARCHIVE=activo. Not active until the new RC3 PR is merged and enabled. Existing NWP capture remains
unchanged. No direct dispatch or variable mutation available here. Bootstrap is local using original verified ZIPs.
The smoke workflow additionally exports the newly refreshed preview.

Observation pilot: XEMA open data nzvn-apee and variable metadata 4fb2-n3yi.
DP Das 1096m, Z3 Malniu 2229m, Z9 Cadí Nord 2145m, coordinates from
https://www.meteo.cat/observacions/llistat-xema. These are contrast
stations, not ski piste instruments. Preserve exact raw response and
variable codes, source timestamps, QC V/T and source metadata. No
time-interval harmonization, sensor-height normalization, model point
matching or scientific pairing yet. Source:
https://www.meteo.cat/wpweb/serveis/dades-obertes/.
Capture workflow must succeed before claiming acquired observations.
Scheduled acquisition not active until merge; observations are still
temporary Actions artifacts until remote archive path is connected. The scheduled operation attempts the XEMA capture and archives the exact source objects in Drive; failed capture remains UNKNOWN.

UI: sticky scrollable ES/EN module navigation, anchor links and tariff
inventory with unknown values, source links and original conditions.
Economics remains homogeneous scenario, no dynamic entitlement. Tariffs are attached to the refreshed bundle and new builds; older snapshots remain unchanged.
No complete NEXUS, screen-reader, pentest or performance audit claimed.
Operational release gate remains false; no merge or deployment.

RC3 uses a separate main-based PR after #205 was merged externally at RC2.
The scheduled workflow writes the full preview and receipt to the private
backend only; the public-repository smoke exports derived preview artifacts.
The folder created by the connected Drive tool is not proof of OAuth access.
