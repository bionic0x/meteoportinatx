# Private ledger checkpoint / Copia privada del ledger

2026-12-17. CLOUD-03: first snapshot 1004Z restored independently in run 50027349303 (12 files, zero errors). This does not establish longitudinal continuity or scientific skill.

ES: El adaptador local reutiliza el cliente OAuth existente y guarda bajo ledger/checkpoints un checkpoint comprimido identificado por SHA-256. Conserva los bytes originales, incluido diario y recibos, sin importarlos como registros nuevos. Comprueba el diario, restaura desde los bytes descargados y vuelve a verificar. Solo se admite inicialmente el pronostico no-baseline open-meteo-forecast CC-BY-4.0 del proveedor open-meteo. Cualquier otro registro bloquea el checkpoint entero: no se filtra el diario ni se modifica el original. La etiqueta de licencia no sustituye la comprobacion de procedencia. No PORTUS, observaciones ni datos derivados de persistencia hasta revisar sus fuentes. No se ejecuta en Actions o Render; no se cambia el ciclo de captura, no se activa la campana y no se emite un recibo de restauracion de campana.

EN: Local operator only. Reuses existing Drive credentials; a content-addressed compressed checkpoint preserves original record and journal bytes. Initial allowlist is deliberately restricted to non-baseline Open-Meteo forecasts. No observations, restricted sources, or public runners. Whole checkpoint fails closed if any record is not admitted. No automatic cycle, no scientific campaign receipt or external attestation.

Commands (only with a real, private, verified ledger and appropriate source rights):
    python scripts/ledger_drive_backup.py push --root "$METEO_LEDGER"
    python scripts/ledger_drive_backup.py restore --digest SHA256 --dest /absolute/private/new-directory

Limitations: 64 MiB uncompressed bound, not a scalable incremental store yet. Lock coordinates with forensic_cycle.py, not arbitrary concurrent writers: stop all other writers before backup. No rollback prevention or independent timestamp, no proof of original data rights, no receipt satisfying the existing separate-filesystem campaign gate. Use restore only into a new private destination; never overwrite a live ledger. Real Drive ledger roundtrip, reviewed admission of observations and persistent acquisition host remain open (#7).

## Incremental v1 / Incremental v1

The second transport uses immutable content-addressed blocks (1 MiB maximum), a bounded manifest and a private staging copy. Previously verified blocks are reused; a growing journal reuses all unchanged blocks. A manifest is written last and read back; the upload checks remote size and SHA-256 but full restore is a separate command. Partial uploads may leave unreferenced blocks, never a new complete manifest. No automatic deletion or retention. The per-record block scheme may incur many Drive metadata requests; batching remains a performance follow-up. Limits: 4 GiB total checkpoint, 32 MiB manifest; quota check conservatively reserves the entire checkpoint size.

ES: parar cualquier escritor que no use .cycle.lock; ejecutar solo en el equipo privado. No se elimina ni modifica el ledger de origen. El SHA del manifiesto se conserva localmente para seleccionar el checkpoint exacto y no confundirlo con una version anterior.

    python scripts/ledger_drive_backup.py push-incremental --root "$METEO_LEDGER"
    python scripts/ledger_drive_backup.py restore-incremental --digest SHA256 --dest /absolute/private/new-directory

Neither command constitutes a 90-day campaign receipt. Source admission remains unchanged. Automated scheduling must wait for a real authorized ledger roundtrip and a persistent private host.
