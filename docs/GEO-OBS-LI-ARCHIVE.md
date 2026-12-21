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
