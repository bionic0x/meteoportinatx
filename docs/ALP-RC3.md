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

## First real smoke and observed schema
Run 50033266917 generated at 2026-12-17T10:37:36.487875+00:00,
restored 192 profiles/15707 vertices/240 hours. Inner preview SHA256
0d095612bf1572b9ca6fce4b42abae47748fc70ef12ae1b49306a27c55c06e25.
Outer artifact 17105612649 SHA256
093ae66655d97ee5e310cd9f38ca1e8518c4f6adcc2e78bc8eca489f3605c4a1.
Saved in personal library. Browser tariff filter initially failed because
render() did not invoke tariffs(); corrected. XEMA raw artifact 17106305576:
3865 source rows (DP 1555, Z3 1114, Z9 1196), 68 metadata definitions,
19 explicit V, 3846 omitted QC. Actual value field valor_lectura. Never
promote omitted QC. No prospective pairs. Original bytes retained even
on failed parsing. Unified regression initially failed on inherited
main manifest mismatch for src/nowcast_backend.py; file itself was
unchanged relative to RC3 base. Only its manifest hash was updated.

## RC3.1 — regression and end-to-end operation smoke

Head 514f2ffc4b6e858bd22ff825d5231f6361c7784f: unified CI,
XEMA (3865 rows, 19 validated), and refresh (23 verified objects)
passed; dashboard failed the scrollWidth assertion. Fix min-width
and zero-minimum grid tracks; keep horizontal scrolling inside the
module navigation. Browser assertions retained and extended to the
entire tariff list and scrolled navigation. No overflow masking.

New end-to-end smoke uses the original terrain artifact ZIP via the
authenticated Actions API and the exact inner RC1 preview. It bootstraps
the existing local backend, runs the same alp_operate entrypoint as the
scheduled private job, reads back every object, and independently
restores the final preview. No Drive secrets, no raw archive upload:
only the derived preview checksum and a summary receipt. This is a
runner filesystem test, not a persistent Drive activation.

Provider acquisition errors remain UNKNOWN; partial raw XEMA evidence
is retained, and archive/readback failures are fatal rather than
being hidden as observation unavailability. Scientific pairing remains
zero; no calibration or operational release.

### Activation from GitHub without a local seed upload

The end-to-end local-runner smoke 50036691861 succeeded with the exact
original ZIPs, 192 profiles, 15707 vertices, 240 hours and all three XEMA
evidence objects captured. The same seed acquisition is now available
in the main-only alp-operate workflow as manual mode bootstrap.
Existing GDRIVE_ARCHIVE=activo and OAuth secrets are required. No
ALP_ARCHIVE flag needed to bootstrap; the normal run/schedule stays
disabled until that flag is explicitly set. No PR can read OAuth.
The bootstrap checks both original hashes and Drive readback, not
just upload success. The seed Actions artifacts still expire; after
expiry use the already retained original ZIPs with the local bootstrap.
Do not reset or overwrite the remote store.

After reviewed merge, owner with repository access may run:

    gh workflow run alp-operate.yml --ref main -f mode=bootstrap
    gh run list --workflow alp-operate.yml --limit 5

Only after a successful bootstrap receipt:
    gh variable set ALP_ARCHIVE --body activo
    gh workflow run alp-operate.yml --ref main -f mode=run

Verify the real operation result. A skipped job is not a successful
archive. To disable recurring operation set ALP_ARCHIVE=inactivo.
No credential values in chat, logs, commits or commands. These are
owner activation steps, not operations performed by this PR.
