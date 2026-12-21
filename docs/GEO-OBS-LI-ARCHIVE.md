# LI private archive and advisory cache policy

Refs #501, #682. Experimental, no production or ledger promotion. Private
snapshot of exact catalogue bytes, replay receipt and any bounded original
native archives. Valid native inputs must agree with the canonical replay,
MD5, SHA-256 and length. Missing products remain missing; a failed original
can be retained without changing its UNKNOWN status. A stale missing
status blocks capture when its file is now present. Hashes check consistency,
not authenticity. Deterministic ZIP, manifest, CRC and bounded entry names,
exclusive publication via hard link on the same filesystem. No overwrite,
network, automatic expiry, deletion, or recurring job. No claim of
filesystem durability across power loss (no fsync).

Usage:
    python src/geo_obs_li_archive.py capture /private/catalogue.md /private/replay.json /private/native /private/snapshot.zip
    python src/geo_obs_li_archive.py verify /private/snapshot.zip

Actual local replay on cycle 0073, exact original decoder blob
971ed052df16c51394c390f79a3a500f5f313a2e: 1/7 decoded, receipt
97426d65427316996ad5bac839c02d3cb6b193cab1a716b4494cff8cc6bb8f22.
Private Drive snapshot 369003 bytes SHA256
789591ae959348c8418659766e48703e09697e737c66706146b1fa7708eab82f.
Independent download, byte equality, verification, native member recovery
and identical complete replay dictionary PASS. Five local synthetic tests
PASS. Source bytes and credentials are not committed. Snapshot verification
is not an independent provider authentication or a recurrent backup proof.

Advisory design: 90 minute hot-cache eligibility, FCI 30 min CALM / 10 min
ALERT or UNKNOWN, LI 10 min, archive 60 min. 20 min experimental freshness
threshold for a complete inventory, not a sensor coverage guarantee.
PARTIAL takes precedence over age and exposes age separately. A caller
must supply UTC-aware timestamps and observed counts/regime. Unknown is
not calm. No eviction permitted without verified archive, but no eviction
or scheduler is implemented here. FCI and radar fusion, complete LI
sequence and actual recurring restoration remain pending.

## Explicit restore attempt

    python scripts/geo_obs_li_restore_check.py /private/snapshot.zip --sha256 EXPECTED_SHA256 --journal /private/restore-journal

Requires an externally retained expected SHA256 and scientific dependencies for real replay. Copies a bounded snapshot into private staging, verifies, restores only approved native members and reruns the LI decoder. Exact whole-receipt comparison, unique append-only attempt records, file and directory fsync on POSIX. Hashes are not authenticity. Two synthetic tests pass locally, and two immediate manual real attempts reproduced the same 1/7 canonical replay; not two hourly runs. No scheduler, network acquisition or external Drive restoration in this command. No source deletion. A scheduler must be installed and observed separately; a repeated check of the same snapshot is not proof of new acquisitions. Missing cycles remain missing. 

## Independent portability diagnostic (not strict restoration)

    python scripts/geo_obs_li_equivalence.py /private/snapshot.zip --sha256 EXPECTED_SHA256 --out /private/new-diagnostic.json

Requires the external archive SHA256, exact native archive manifest and both canonical replay hashes. All fields must match byte-for-byte in canonical JSON except the finite nonnegative float products[i].nearest_all_rows_m in a native diagnostic product. Fixed absolute tolerance 1e-6 m, no relative tolerance, no changes to counts, thresholds, missingness, quality or identities. Strict replay checker unchanged; NUMERIC_EQUIVALENCE_ONLY is never strict restoration or operational promotion. Actual two 7-product snapshots independently replayed using unchanged decoder; 7 and 6 differing distances, maximum 1.0477378964424133e-9 m. Five synthetic tests passed locally. No new acquisition, recurrence or cloud persistence claim.

## Owner-local latest-first autonomy candidate

The existing hourly runner, selective gap recovery, V2 supervisor and macOS plist preview are available as experimental scripts. No scheduled acquisition workflow is introduced. Use the existing owner-local candidate and virtualenv; dry-run is default. Explicit live execution: at most the latest mature UTC hour plus one oldest incomplete hour in a 12-hour default (1–24 configurable) lookback; no backfill if latest is incomplete or a new window matured. Per acquisition process group timeout 240 s, admission guard 60 s before next minute-8 trigger. Original acquisition lock remains authoritative. Local mirror is optional, explicitly selected existing private Drive folder, at most six new complete captures per tick, never overwrite. Verify remote readback separately. Local filesystem operations and sleep can delay execution; no permanent sleep changes, global disk cap or eviction. Interrupted attempts preserved, even without final hourly receipt. Preview prints candidate plist only, never installs. Strict restoration unchanged, no operational/ledger/recurrence promotion.

Tests: 19 offline regression cases (synthetic transport fixtures by default; separate real-archive mirror trial). Independent nine-hour original Drive readback verified 63 product slots, 55 distinct native files, 8 exact boundary overlaps; all nine replays numerically equivalent, 58 distance-only differences max 1.3387762010097504e-9 m. No private originals, hashes of credentials, or live provider access in CI.

## V2.1 candidate: persistent recovery and independent local sync

Keep the original V1 LaunchAgent and existing local runner unchanged. The V2.1 candidate is opt-in. The code-only offline CI artifact contains the V2.1 supervisor and its two V2 helper scripts; extract them together into a separate private local directory. Run it with the original runner's absolute virtualenv interpreter. Execution requires the exact EUMDAC 4.0.0 distribution and executable from that environment; the supervisor prepends its bin directory to the subprocess PATH. No credentials are read or printed. Dependency errors, lock contention, a deferred latest hour and a failed backfill are distinguishable. A zero child exit is insufficient without a verified complete archive. No network request occurs by default.

The private SQLite journal remembers observed rolling-window gaps across restarts. Explicit paired seed dates (1–24 mature closed UTC hours per seed) allow known older gaps to enter the queue. The scheduler still admits at most the latest hour and one historical hour per invocation, with existing time guards. Historical failures rotate with 15-minute exponential backoff capped at six hours. No claims are made about provider retention. A separate local mirror acknowledgement queue tracks verified bytes for each explicit destination, with at most six newly copied captures per pass. It can drain even older completed hours using `--sync-only --execute --drive-dir <private-existing-folder>`; no EUMETSAT acquisition is invoked in sync-only mode. Acknowledgements are local only and do not prove later retention or independent cloud restore. The seed must be repeated if the private queue is lost; raw archives and previous receipts are never removed.

Before installing any new agent: verify code artifact SHA256, test manual execution with the owner environment and a private Drive destination, independently read back the remote bytes, repeat through wake/restart, and establish 24 h recurrence with original receipts. Keep operational, ledger and cloud-persistence promotion flags false. This PR does not install a scheduler, modify main or grant credentials.

### Reversible macOS agent migration candidate

The code-only package also includes `li_agent_v21.py`. Default invocation is read-only preview; give the existing, separately mounted private Drive folder with `--drive-dir`. Review the original and proposed arguments and SHA-256. Only after the offline and unified gates pass, use the same command with `--activate` during minutes 15–50 of a local hour, while the original agent is idle. The installer checks the original schedule/label and environment, holds both acquisition locks during the switch, preserves the original plist bytes in a private `.plist.v1-original` backup, and reuses the same label and minute-8 schedule. It does not force a new acquisition, run a second agent, or change sleep settings. A failed bootstrap attempts restoration of the previous plist and job; if launchd itself is unavailable, inspect the backup and job status manually. `--rollback` restores V1 with the same idle guards. A registered job is not evidence of recurring execution. Require 24 consecutive mature UTC windows with independently read-back archives and timestamped scheduler receipts before promotion; missing or deferred windows remain explicit. macOS launchd calls are mocked in Linux CI; the actual switch is owner-local and must be verified separately.


## V3 Drive API reconciliation (experimental, stacked on V2.1)

Separate single-capture transport CLI: no EUMETSAT request, no Finder, no
scheduler install. Requires an existing explicitly authorized private Drive
folder ID, existing private receipt journal, original local complete capture,
and operator-provisioned Application Default Credentials with the appropriate
Drive scope. Use a dedicated least-privilege identity where possible; never
commit tokens, client credentials, private paths or originals. Default mode
only reads remote objects (writes a local audit receipt); `--execute` permits
creation of missing folders/files only. A matching existing folder/file must
be unique; conflicting bytes or duplicate names fail closed. No update, delete,
or automatic retry of an ambiguous POST. Use a single authorized writer per
destination; Google Drive does not enforce unique sibling names.

    python scripts/li_drive_reconcile_v3.py --runner PRIVATE_RUNNER --capture PRIVATE_CAPTURE --folder-id PRIVATE_FOLDER_ID --journal PRIVATE_JOURNAL

Append `--execute` only after confirming the destination. Install google-auth
and requests in an isolated runtime as needed. The two remote originals
(snapshot and hourly receipt) are read back, checked against original bytes,
and independently restored to temporary private staging using the existing
archive verifier. A new append-only local audit receipt records per-capture
persistence; original receipt remains untouched. Remote readback is not a
fresh decoder replay. No global retention or recurrent restore flag is set.
Transport tests use synthetic bytes and mocked archive checks; actual OAuth,
Drive permission, HTTP behavior and scheduled recurrence require a live trial.
Manual V2.1 queue integration is available; automated bounded scheduling remains subsequent work.

Recurrence acceptance proposal: at least 24 consecutive mature UTC windows
with unique scheduled execution evidence, complete native archive and verified
remote readback for each; record missed/late executions independently of
backfills. Separate strict scientific replay from numeric-equivalence
diagnostics and byte restoration. Never count multiple manual restores of
one snapshot as recurrence. Do not promote production or ledger here.

## V3 manual queue drain (experimental)

    python scripts/li_drive_reconcile_v3.py --runner PRIVATE_RUNNER --queue-root PRIVATE_V21_ROOT --folder-id PRIVATE_FOLDER_ID --journal PRIVATE_JOURNAL --queue-limit 1 --execute

Use the existing private V2.1 database and shared tick lock; no scheduler or
provider acquisition is invoked. One to six eligible complete UTC hours per
explicit invocation, oldest eligible first to prevent indefinite starvation of
historical archives when new acquisitions arrive every hour. Acquisition itself
remains latest-first. Hours still in backoff do not block other due hours.
Every candidate is reverified locally;
different verified snapshot hashes for one hour fail closed. Same-hash
candidates are selected deterministically by capture name, with the selected
receipt hash independently matched. The cloud_v3 table is separate from the
local mirrored table, keyed by destination and UTC hour. Acknowledgement
requires original byte restoration and an append-only certification receipt
written first. Errors remain UNKNOWN with a 15-minute to six-hour retry
delay; remote conflicts are never overwritten. A prior acknowledgement is
not proof of later retention; recurring restoration must be tested separately.
Queue reports deliberately leave global persistence, recurrence, operational
and ledger flags false. This manual path can hold the existing tick lock
during network I/O; do not invoke it concurrently with the installed agent
or near its next acquisition. No live OAuth or production promotion claimed.

## V3 offline native archive coverage (experimental)

    python scripts/li_drive_reconcile_v3.py --runner PRIVATE_RUNNER --coverage-root PRIVATE_V21_ROOT --coverage-start START_UTC --coverage-end END_UTC --journal PRIVATE_JOURNAL

Supply 1–24 mature closed UTC hours; no credentials, Drive destination or
provider request. The source archive is revalidated and only a new local
audit receipt is written. For each complete verified hour, index the exact
native product ID and the SHA-256 from the reverified archive manifest.
Repeated identical ID/hash pairs across query boundaries count once in the
unique product inventory; retain every occurrence and original ZIP. Different
hashes for the same ID mark every affected hour UNKNOWN_PRODUCT_CONFLICT.
Different verified snapshot hashes for one hour remain ambiguous rather
than selecting silently. Missing or partial hours remain unknown. Hour
coverage is the fraction of expected mature query windows with verified
nonconflicting complete archives, not detection efficiency, spatial coverage,
continuous sensor uptime or a count of flashes. Distinct product IDs are
not merged merely because their bytes match. No cross-product flash-event
deduplication or physical coverage is claimed. No operational, ledger,
cloud persistence or scheduled restoration promotion.

## V3 punctuality and authorization diagnostics

    python scripts/li_v3_audit.py --runner PRIVATE_RUNNER --journal PRIVATE_JOURNAL punctuality --root PRIVATE_CAPTURE_ROOT --start-utc START --end-utc END

Offline diagnostic only. Uses mature closed UTC hours and reverified complete
archives. Reports first successful complete capture and first qualifying live
completion separately; a live completion by 15 minutes after the window end
is a punctuality proxy, not scheduler proof. Local replays, partial attempts,
timeouts, missing hours and conflicting snapshots are separate. A later
recovery cannot erase earlier failure receipts. No promotion or recurrence
claim, even if all hours meet the deadline.

    python scripts/li_v3_audit.py --runner PRIVATE_RUNNER --journal PRIVATE_JOURNAL auth-probe --folder-id PRIVATE_FOLDER_ID

Uses existing operator-provisioned Application Default Credentials and the
same Drive scope as V3 write mode. GET only; checks exact destination identity,
folder type, trash status and reported capabilities. Read permission and
reported canAddChildren do not prove a successful upload or refresh recurrence.
No credentials, personal paths, or private receipts in GitHub. Authentication
errors retain only the exception class. Use an isolated authorized runtime.
After a successful probe, run single-capture V3 read-only, then explicitly
allow a missing-object create in a dedicated private destination and verify
both remote originals. Never install a scheduler from this diagnostic.

## Owner-local OAuth bootstrap (V3, no gcloud required)

The connected chat account is not an autonomous runtime credential. Enable
Google Drive API in an owner-controlled Google Cloud project, configure the
OAuth consent screen, and create a Desktop application OAuth client. Store
the downloaded client JSON in a local owner-only directory outside any Git
checkout or synced Drive folder (directory mode 0700, file mode 0600).
Use an isolated Python environment with google-auth, google-auth-oauthlib
and requests. Do not copy client JSON or refresh tokens to Drive or GitHub.

    python scripts/li_v3_oauth.py --client-secrets PRIVATE_CLIENT_JSON --credentials-file PRIVATE_NEW_ADC_JSON --folder-id PRIVATE_FOLDER_ID

The explicit command opens the owner's browser with a loopback callback
and PKCE. It requests offline authorization, forces refresh, and checks
the exact folder identity and declared capabilities via GET before publishing
a new owner-only authorized-user file. It never replaces existing credentials
and never uploads anything. Full Drive scope is needed by this candidate for
existing archived objects; it is broader than a single folder. Use only an
authorized identity and the explicit private destination. For external apps
in Testing, refresh tokens can expire after seven days; configure appropriate
publishing/verification or approved personal-use policy before recurrence.

    python scripts/li_v3_audit.py --runner PRIVATE_RUNNER --journal PRIVATE_JOURNAL auth-probe --folder-id PRIVATE_FOLDER_ID --credentials-file PRIVATE_NEW_ADC_JSON --force-refresh

The explicit credentials file avoids reliance on an interactive shell's ADC
environment. The existing reconciliation command also accepts
--credentials-file PRIVATE_NEW_ADC_JSON. No changes to the installed agent:
first validate fresh-process refresh, then read-only restore, then explicitly
create missing objects in a private test destination. A read or capability
check never certifies writes. Do not publish private OAuth receipts without
review; only sanitized aggregate states may be shared.

## Reuse the existing archive OAuth identity first (preferred)

MeteoPortinatx archive_store.py already implements OAuth refresh using
GDRIVE_CLIENT_ID, GDRIVE_CLIENT_SECRET, GDRIVE_REFRESH_TOKEN and
GDRIVE_FOLDER_ID. It is configured for the narrower drive.file scope.
Do not rotate these secrets or request full Drive access unnecessarily.

    python scripts/li_v3_archive_auth.py

Run with the already-authorized environment. A new archive store refreshes
the token and validates its configured folder using GET only. Reports
omit destination identifiers, credentials and provider error bodies.
Configured drive.file visibility is app-specific; an invisible file is
not proof of absence. V3 accepts --archive-env for single-capture
read-only reconciliation against that exact configured root. Missing
visible objects become UNKNOWN_NOT_VISIBLE_OR_MISSING. No writes in
this mode: mixed Desktop/API folders cannot guarantee unique names
with drive.file visibility. Establish a dedicated app-owned namespace
and explicit write policy before adding scoped write support.
The broader desktop OAuth bootstrap remains optional and requires
separate owner consent only if full existing-file visibility is needed.


## V3 native quality and time-support diagnostic

    python scripts/li_v3_native_quality.py PRIVATE_SNAPSHOT --sha256 EXTERNALLY_RETAINED_SHA --out NEW_PRIVATE_RECEIPT

Read-only on original archives; reuses the unchanged sequence decoder to
verify native identity, manifest and body chunks. Output is a new exclusive
receipt. The EUMETSAT MTG LI Level 2 data guide appendices (v1,
17 November 2023, p. 39, A.6.1.4) define truncated_flashes as indices of
duration-limited flashes, not corrupt records; flash_filter_confidence is
inverse (0 high confidence, 1 low). Retain both zero- and one-based index
hypotheses; 3000 ms is a diagnostic comparison threshold, not a configured
provider contract. No automatic merging or exclusion of truncated records.

Independent native inspection of two adjacent verified private snapshots:
14 product slots, 13 unique product identities, one byte-identical overlap,
226198 flash rows, 122 before native cycle start, zero at/after cycle end,
53 truncated indices. Under zero-based indexing all 53 durations are
3000–3101 ms; under one-based indexing none reaches 3000 ms (1–1085 ms).
All 13 products have clear reported L1b warning flags and auxiliary status.
No strict-cycle recorded centres within 50 km of Portinatx in this sample.
These findings do not establish local pixel coverage, flash detection
efficiency, physical deduplication or an all-clear. Preserve all rows and
reconstruct event-time support before estimating rates; absence of local
detections without valid exposure remains unknown. Physical density and
lightning jump deliberately null. No operational or ledger promotion.

Reference: https://user.eumetsat.int/resources/user-guides/mtg-li-level-2-data-guide

## Isolated scoped Drive persistence trial

Use the existing archive OAuth identity. Explicitly selected numeric run ID
creates one new `li-v3-validation-<run-id>` folder under the configured root.
No update, delete, overwrite, scheduler or production path is permitted.
The synthetic JSON canary certifies byte transport only. If one of at most
six app-visible candidate captures is complete and verified, copy its exact
original ZIP and hourly receipt to the new namespace via V3 reconciliation.
An app-visible inventory is not proof of global Drive visibility or sensor
coverage. The trial marker is published last; interrupted objects are retained.

    python scripts/li_v3_persistence_trial.py write --run-id RUN_ID --execute
    python scripts/li_v3_persistence_trial.py restore --run-id RUN_ID

Run restore in a fresh process/job using a new OAuth refresh; it independently
checks the canary, marker and, when available, the original and copied
meteorological archives. Existing trial namespaces fail closed on write.
Do not place private bytes or hashes in CI artifacts/logs. A successful
synthetic canary is not real LI persistence or recurrence. Keep all global
promotion flags false.


## V3 nominal-event-time series (diagnostic only)

    python scripts/li_v3_event_time.py --snapshot PRIVATE_SNAPSHOT EXTERNAL_SHA256 --start-utc START --end-utc END --bin-seconds 120 --out NEW_PRIVATE_RECEIPT

Repeat --snapshot PATH SHA256 for adjacent verified archives (maximum 26).
Explicit UTC-aligned half-open bins of 60, 120, 300 or 600 s; interval at most
24 h. Exact duplicate native product identities and hashes count once;
different hashes for an identity fail closed. Nominal timestamps assign
received rows to bins even when delivered in a later native cycle. Report
strict-own-cycle counts separately, repeated raw IDs without removing them,
and union of verified native time support (seconds) with clear reported
quality support. Fully unsupported bins with no received rows are null, not
zero. A raw zero in a supported bin is not a physical all-clear; point-centre
counts within 5/10/20/50 km are not pixel coverage or flash extent.
The last delivery tail may be incomplete, and even interior bins lack
certified physical exposure. Local exposure, flash density, physical
deduplication and lightning jump remain unverified/null. Original bytes and
decoder unchanged; new private diagnostic receipt only. No live acquisition,
credential access, scheduling or ledger promotion.


## V3 two-sigma lightning-jump reference kernel (research only)

    python scripts/li_v3_lightning_jump.py PRIVATE_CELL_REPORT --out NEW_PRIVATE_RECEIPT

Reference calculation follows the seven two-minute bins (14 min spin-up),
five previous rate differences, sample standard deviation (ddof=1),
current flash rate >10/min and current rate change >2 sigma convention
described in https://doi.org/10.1175/JAMC-D-22-0144.1 and
https://pmc.ncbi.nlm.nih.gov/articles/PMC5749929/ . It computes individual
candidate bins, not storm alert persistence or hazard decisions. Zero
baseline variance above activation yields UNKNOWN rather than infinity.
The current derivative is not part of its reference distribution.

The future li-cell-flash-bins-v1 input contract requires a stable tracked
cell ID, contiguous UTC-aligned two-minute bins, full native and clear
reported-quality seconds, physical flash counts, explicit per-bin
exposure/deduplication/tail/cell-assignment assertions, and evidence
SHA256. Input canonical receipt hash is checked, but assertions and
evidence hashes are not authentication of real scientific provenance.
The reference kernel explicitly marks source_evidence_authenticated false.
Raw li-event-time-diagnostic-v1 receipts are rejected as unqualified,
including apparent zero-count bins. No real exposure producer is available
here, so no operational or ledger promotion. Separate synthetic tests
exercise math, gates and missingness. No physical density or local all-clear.

AF (EO:EUM:DAT:0686) is an event-variation proxy, not an absolute flash
count. AFA (0687) maps optical flash extent; a flash may contribute to
multiple grid pixels. Do not sum those pixels as unique flashes or treat
missing/zero sparse fields as valid exposure. Need independently validated
time-varying instrumental validity and cell assignment, before joining
those products with LFL and FCI. See EUMETSAT collection descriptions.

## One-time native LI cloud acquisition and scoped persistence

Use the already authorized EUMDAC_USER/EUMDAC_PW identity with EUMDAC 4.0.0
and the existing archive OAuth variables. No token transfer from Mac.
Exactly one latest mature UTC hour. Match the independent catalogue IDs
and MD5, stream each ZIP with the native byte cap, and reuse the strict
hourly capture/restore pipeline. A fresh private namespace is create-only.
Complete native archives and original hourly receipts are written and
verified via V3; incomplete attempts preserve their original receipt and
any verified partial snapshot, without claiming native completeness.
A second job independently restores the archive, verifies marker/receipt
hash links and reruns the strict scientific replay. No native artifacts,
credentials or private identifiers in public CI; no cron, installed agent
change, ledger eligibility or operational promotion.

    python scripts/li_v3_native_persist.py write --run-id RUN_ID --execute
    python scripts/li_v3_native_persist.py restore --run-id RUN_ID

An incomplete or failed acquisition is not a zero-lightning observation.
If Drive itself fails, retention of temporary runner files is not guaranteed.


## V3 sparse AF/AFA candidate (format-level, no spatial exposure)

    python scripts/li_v3_sparse_accumulation.py PRIVATE_NATIVE_NC --sha256 EXTERNAL_SHA --kind AF --out NEW_PRIVATE_RECEIPT

Use AF (0686) or AFA (0687), externally retained SHA256 of the extracted
native NetCDF member, not the enclosing ZIP. Candidate recognizes documented
accumulation_start_times, accumulation_offsets, x/y and flash_accumulation
or accumulated_flash_area arrays, three L1b warning arrays and 1..5568
grid indices. Requires a bounded file and arrays, monotonic starts and
zero-based nondecreasing offsets; repeated offsets may represent empty
slices. This offset interpretation and full dataset schema must be
confirmed against actual native files. Do not infer the final accumulation
duration, fill absent sparse pixels as zero, sum AFA as unique flashes or
treat clear warning flags as a spatial exposure mask. Reports raw
contributing and positive pixel counts and raw maximum, not physical rates.
No geolocation, pixel area or native product archive ingestion yet.
Diagnostic only, no ledger or operational promotion.

Source: EUMETSAT EUM/USC/DOC/23/1387640, 17 November 2023, pp. 55, 69–70,
https://user.eumetsat.int/s3/eup-strapi-media/MTG_LI_Level_2_data_guide_Appendices_5967c5a472.pdf
and public collection description EO:EUM:DAT:0686.
Nine synthetic tests (including both HDF5 fixture schemas); actual AF/AFA decoding and provider
exposure evidence remain pending.

## Explicit historical hours and V2.1 cloud acknowledgement

The native candidate accepts --hour-start START_UTC for one mature closed
hour. The original acquisition receipt records actual execution time, not
the historical reference time. Independent restore checks the requested
interval against the signed receipt. No historical run counts as scheduled.

Restore optionally accepts --queue-root PRIVATE_V21_ROOT, an existing
private V2.1 database with its usual tick lock. A separate cloud_native_v3
table is keyed by destination and run ID. Only a verified complete
independent strict replay can write an append-only private acknowledgement
receipt, before SQLite commit. Repeated run IDs must match their original
identity and retained certification. Conflicting snapshot hashes for the
same hour are not counted as certified unique hours. Local hours.complete,
mirrored and cloud_v3 are untouched. The database is a derived index;
a fresh runner can reconstruct it by explicitly restoring known run IDs.
No database, private receipt or native bytes in public CI artifacts.

## Independent restoration evidence

Fresh private li-v3-evidence-BATCH-RUN namespaces retain the complete original hourly receipt, marker and independent strict replay receipt, with a canonical SHA-256 envelope. No original namespace is changed. Publish explicitly using li_v3_restore_evidence.py publish --batch BATCH --run-id RUN --hour-start START --execute. A separate read command (same arguments without --execute) validates the receipt links and current remote marker/original receipt. Content hashes are not third-party digital signatures. Readback does not rerun scientific replay. Historical evidence is not scheduled execution; no operational promotion.

## FCI selective crop and recurrence acceptance

The FCI reader is copied from main blob 50f92fcbf9205e751f0248adf209601d8b140036, without changing production. A one-shot FDHSI pilot downloads at most eight selective entries (512 MiB aggregate cap), retains source entry SHA-256 and exact calibrated IR 10.5/WV 6.3 crop coordinates and arrays for Portinatx and Pirineo, requires at least 95% finite positive paired pixels, and publishes only a private bounded crop archive plus receipt. Independent restoration recomputes crop statistics; this is calibrated-crop replay, NOT native NetCDF redecoding or instrumental QC. No native chunks are retained in this pilot. No alert or operational promotion.

The 24-hour recurrence acceptance helper distinguishes scheduled, on-time, late, duplicate, historical and missing evidence; it never authenticates input scheduler metadata itself. Use trusted scheduler records and independently verified private receipts. Manual backfills cannot qualify. New cron activation requires the default branch and separate operational authorization; no main changes here.

## Joint LI/FCI hourly candidate

FCI target mode chooses the latest sensing end at or before the LI query end, within 600 s. Joint evidence stores verified LI original/replay receipts, FCI crop receipt and trusted GitHub run metadata in a fresh private namespace; readback checks both remote payload hashes and the exact marker/receipt links. The audit command queries the actual GitHub Actions API for explicit run IDs, checks same workflow and exact head, first scheduled attempt, successful completion and the private joint evidence. The 15-minute deadline covers the entire completed workflow (conservative), not just acquisition. A 24-hour certification is only possible after 24 qualifying scheduled runs. The candidate cron remains disabled by an explicit repository variable and is not active on the development branch. FCI is one aligned crop per hour in this candidate; the existing 10/30-minute adaptive production loop remains separate. No operational promotion.

## Selected FCI native replay and adaptive cache policy (stacked candidate)

Native pilot stores only selected FDHSI NetCDF chunks, their original filenames and SHA-256 links, plus calibrated crop. Limits: 128 MiB per object, 256 MiB selected aggregate. Restore re-decodes original files in a fresh process and checks each calibrated pixel and coordinate, including NaN masks. The crop receipt retains its original crop-only scope; a separate native envelope and independent job establish the stronger claim. No whole-disk acquisition, no writes outside one new private namespace, no operational promotion.

The pure adaptive policy requests 30 minutes only with fresh, error-free LI and zero counts in both domains; otherwise 10 minutes, with a 60-minute activity hold. Verified cached FCI can be context for at most 90 minutes from sensing time and never becomes a new observation or archive proof. Actual recurring cache I/O and deployment remain separate gates.
