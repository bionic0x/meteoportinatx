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
