# H10.6 P0.2 — Paired SWE manifest transport / Transporte de manifiestos

Refs #480, #485, #491. The local receipt audit is extended to a complete
paired batch. It uses the existing archive_store backend interface, with no
new provider calls, workflow schedule or credentials. The six forecast
receipts must match the exact H9/H10 values, identities, issue and capture
times and configuration/evidence digests in the three ordered lead snapshots.

## Storage contract

- Source: existing local SHA-256 object store, one manifest digest provided
  by the caller. Validate all dependencies before any write.
- Backend objects: `alp/runs/h10-paired-swe/objects/<prefix>/<sha256>`.
- Completion marker: `alp/runs/h10-paired-swe/manifests/<sha256>.json`.
- `preserve_batch(root, store, digest)`: write immutable dependencies through
  the existing put contract, compare exact bytes on get, then publish the
  manifest last and verify its bytes. A failed transfer can leave orphan
  dependencies; never treat those as a complete batch.
- `restore_batch(store, digest)`: read-only restoration of manifest and
  dependencies. No local cache is used. It checks hashes, canonical envelopes,
  declared chronology, ordered 24/48/72-hour pairs, result/input linkage,
  shared support, initial observation binding using H10.1, and bounds on
  declared mass/energy residuals. The configured backend identity is reported;
  a local test backend is not evidence of real Drive preservation.

## Boundaries / límites

This is graph and byte integrity, not a physical replay or an independent
timestamp. A fully self-consistent fabricated batch could pass these checks;
source authenticity, actual spatial representativeness, runtime/configuration
attestation, independent timestamp and instrumental validation remain separate
gates. The declared conservation residuals are checked, not recomputed here.
Source file digests are recorded in policy but source bytes are not restored
by this module. A valid local-clock time is not evidence that the forecast
existed before the weather event. No scorer is called.

ES: el transporte reutiliza LocalStore/GDriveStore, sin crear un segundo
archivo meteorológico. Las pruebas usan únicamente disco temporal y
manifiestos sintéticos con el contrato de #491; no acreditan una operación
real de Google Drive. El manifiesto se publica al final. No se habilitan
scoring, calibración ni release operativa. Pendiente el primer lote real,
la prueba extremo a extremo con el productor #491, y el testigo temporal
independiente que vincule un hash exacto a una fecha de existencia anterior
al comienzo del periodo objetivo.

Test: `python -m unittest discover -s tests -p test_alp_h10_paired_manifest_store.py -v`.
The unified regression discovers this test module; no additional acquisition
or standalone workflow is introduced.
