# GEO-OBS LI cloud pilot (CLOUD-01)

Status: experimental, no acquisition or scheduler, no production promotion.

This branch is stacked on PR #710. Existing Mac V2.1 remains the sole active LI acquisition path. Reuse the repository's existing `archive_store.GDriveStore` and OAuth environment variable names; no new OAuth app or root is required unless the existing app cannot access its root. The current OAuth scope is drive.file, so visibility of the app-created archive root must be verified before live use. No secrets in PR jobs, artifacts, output or code.

## Transport contract

The new LI transport writes only to the private archive root's `li-cloud-v1/` prefix. ZIP and original hourly receipt are content-addressed. The exact immutable hour marker is written last and independently read back. Restore requires the externally retained marker SHA-256, verifies both objects and signed receipt, and refuses an existing destination. Archive integrity is not a new scientific replay. The existing provider and archive caps remain unchanged. Single writer per namespace is required; the current storage backend is not a distributed lock. Session storage must be private. No deletion, overwrite or automatic promotion.

Local CLI: `python scripts/li_cloud_store.py --backend local --store-root PRIVATE_STORE --execute publish PRIVATE_CAPTURE`. Restore with `--start UTC_HOUR --receipt-sha256 HASH --marker-sha256 HASH --dest PRIVATE_RESTORE_ROOT` after the restore subcommand. Both store and destination must already exist outside the checkout. Without --execute this is preview only. The gdrive backend also requires an explicit private --session-root. Credentials are supplied through the existing four GDRIVE_* environment variables, not CLI arguments. Do not execute against live storage before owner authorization and root visibility/readback checks.

## Acceptance sequence

1. Cold Linux runner preview and offline transport tests, no network acquisition.
2. Owner-controlled EUMETSAT noninteractive auth; validate one token and one exact mature hour with the same decoder. Check provider terms and credentials without printing tokens.
3. Reuse existing Drive API secrets in a separately approved trusted runtime; verify quota, root identity and one write/readback/restore in a pilot namespace. Do not assume ChatGPT connector access is runtime OAuth access.
4. Durable state: single-writer lease, atomic journal/SQLite checkpoint and independent cold-worker recovery. Do not use Actions cache as the authoritative database. Reconcile against verified immutable hour markers.
5. Explicit cloud live pilot on a disjoint historical UTC window, then compare with Mac and freeze receipts. No overlap with current hourly owner.
6. Only after successful restore and recurrence checks, transfer primary ownership to a dedicated cloud worker, preserve V1/V2.1 rollback, and certify 24 h then 7 days with Mac off. No billing change in this pilot.

No schedule added. The offline workflow exercises Linux and local storage using synthetic data, not a real Drive or EUMETSAT request.

## CLOUD-02: explicit EUMDAC 4.0 OAuth2 SDK pilot

`li_cloud_acquire.py` is separate from the Mac CLI acquisition path. It accepts one explicit mature UTC hour and a private existing root outside Git. Default is read-only preview. With `--execute`, use the pinned EUMDAC 4.0.0 SDK, owner-authorized `EUMDAC_USER` and `EUMDAC_PW` supplied by the isolated runtime secret manager, never as command arguments. The username/password method follows the provider's EUMDAC 4 OAuth2 migration example. Do not copy the existing Mac token file. This is a candidate authentication path, not a proven unattended refresh lifecycle. Confirm the provider's permitted authentication and token policy in the real isolated runtime; prefer a separately scoped machine credential if available.

The SDK transport streams only exact validated catalogue product IDs, rejects oversized downloads while reading, verifies MD5, publishes exclusive same-filesystem links and then delegates to the original hourly decoder and restore checks. A job-level hard timeout is still required: the stream deadline cannot interrupt a blocked socket or SDK call. No credentials in public PR jobs, caches, artifacts, output or diagnostics. Suppress SDK logging and emit only sanitized failure types. Before live use, ensure the runtime's HOME, temp and token cache directories are private, and that no provider logs or tokens become artifacts.

Example in a trusted, explicitly authorized private runtime after gates pass: `python scripts/li_cloud_acquire.py --root PRIVATE_ROOT --start-utc 2026-12-19T12:00:00Z --execute`. Choose a historical hour known not to overlap the live Mac owner and still available from the provider. The example date is not a guarantee of retention. First run without --execute. A successful one-hour receipt does not imply continuous auth renewal, remote persistence or operational promotion.

The dedicated offline CI installs EUMDAC 4.0.0, checks API signatures without invoking authentication, and runs mocked stream/checksum/deadline/idempotency tests. Actual token issuance, download, Drive access, and independent remote restore are still live acceptance gates.

## CLOUD-03: root identity and independent API readback

The existing main workflow archive-gdrive.yml already provides an owner-dispatched mode prueba: it uses the four existing secrets, uploads a small synthetic object under pruebas/, reads it back and checks quota. This is the least invasive way to test existing runtime OAuth now; do not choose real or change GDRIVE_ARCHIVE for this test. The connector does not itself grant GitHub Actions runtime access.

For the LI-specific gate use li_cloud_drive_preflight.py. Default is preview with no client. In a trusted isolated runtime, provide the existing GDRIVE_* secrets and independently set LI_EXPECTED_DRIVE_ROOT_ID to the owner-verified archive root ID. Use --execute --session-root PRIVATE_EXISTING_DIR for root identity, non-trashed folder, Drive shared=false metadata, permission to add children, and at least 2 GB free. The shared flag is not an exhaustive permissions audit. Explicit --write-probe writes one unique synthetic JSON under li-cloud-v1/preflight/ and reads it back through a fresh OAuth client, checking exact bytes and SHA-256. No observations, destructive writes, or credentials in logs. The synthetic probe remains in the private archive. This is not a scientific replay or a cross-process recurrence certificate. Session files for this short probe are ephemeral; durable resumable storage is still required for real observations.

Offline CI verifies wrong root, shared/trashed/unwritable folder, low/unknown quota, corrupted readback, cold-client readback, and preview. Live use requires owner-approved runtime authorization and reviewed code; no PR job receives secrets. Preserve Mac acquisition ownership until a remote pilot passes.

## CLOUD-04: durable logical SQLite checkpoints

The cloud queue has its own cloud_hours schema, separate from the Mac's local mirror acknowledgement table. Persist logical rows as canonical JSON rather than copying a live SQLite database or its WAL. Each checkpoint stores an immutable content-addressed state object, read back before writing the numbered commit marker. The marker links to the previous marker digest. Stale parents, missing generations, duplicate names, invalid rows and changed bytes block publication or restore. Recovery needs an explicitly trusted anchor (generation and marker SHA-256 retained independently); a listing alone is not trust. The loader checks the selected marker and immediate predecessor, not a full historical chain audit. Restore recreates SQLite at a new private path and never replaces an existing DB.

A completed cloud hour requires both the original receipt and marker digests, and exact independent archive restoration. Cold restore returns QUEUE_RESTORED_UNRECONCILED. Recheck all referenced archived captures before choosing due work; an integrity or network error blocks scheduling rather than declaring false completeness. Pending rows persist outside the 24-hour rolling window, with capped exponential retry backoff. Due selection returns up to two eligible hours (latest eligible, then oldest due). The future orchestrator must prioritize the latest mature window and prevent a historical acquisition if it cannot complete. Seed known elapsed windows explicitly, in chunks of at most 24 hours; automatic outage discovery is not yet implemented.

This is a single-writer storage contract, NOT distributed mutual exclusion. Google Drive's list/create sequence is not an atomic lock, and neither GitHub Actions cache nor a local flock can coordinate independent machines. The future live pilot must use one trusted execution environment, repository-wide concurrency for every LI writer in Actions, and an external durable ownership/fencing mechanism before allowing multiple runtimes. Mac remains sole active primary until explicit cutover. No automatic scheduling, state upload or migration in this change.

Pilot bounds: 20,000 tracked hours/markers and 8 MiB state; reconciliation currently reads back all referenced archives, which is deliberately conservative but unsuitable for unbounded history. Incremental verified indexes, periodic full replay, durable anchor storage and interruption-safe orchestration remain acceptance gates. The offline CI exercises restart, stale parent, interrupted publication, tamper detection and proof reconciliation using synthetic archives. No real Drive checkpoint has been published by this module yet.
