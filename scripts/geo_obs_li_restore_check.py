"""One private LI restore/replay attempt. No scheduler, network or deletion of originals."""
import argparse
import io
import json
import os
import re
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import geo_obs_li_archive as archive


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def restore_check(snapshot, expected_sha, journal, replay=None):
    """A new receipt per attempt; compare whole replay, never upgrade coverage."""
    snapshot, journal = map(archive.private_path, (snapshot, journal))
    if not re.fullmatch(r'[0-9a-f]{64}', expected_sha):
        raise ValueError('external expected SHA256 required')
    journal.mkdir(mode=0o700, parents=True, exist_ok=True)
    started = utc_now()
    result = dict(schema='li-restore-attempt-v1', started_utc=started,
                  expected_archive_sha256=expected_sha, state='UNKNOWN',
                  operational=False, recurring_restore_verified=False,
                  provider_auth_verified=False, schedule_installed=False)
    try:
        raw = archive.read_bounded(snapshot, archive.MAX_TOTAL)
        if archive.sha(raw) != expected_sha:
            raise ValueError('external SHA256 mismatch')
        with tempfile.TemporaryDirectory(prefix='.li-restore-', dir=journal) as tmp:
            tmp = Path(tmp)
            staged = tmp/'source.zip'
            staged.write_bytes(raw)
            checked = archive.verify(staged)
            if checked['archive_sha256'] != expected_sha:
                raise ValueError('staged SHA256 mismatch')
            native = tmp/'native'
            native.mkdir(mode=0o700)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                cat = z.read('catalogue.original')
                original = archive.strict_json(z.read('replay.json'))
                for name in checked['manifest']['files']:
                    if name.startswith('native/'):
                        # Names already validated by archive.verify; no extractall.
                        with (native/Path(name).name).open('xb') as f:
                            f.write(z.read(name))
            if replay is None:
                from geo_obs_li_sequence import replay
            restored = replay(cat, native)
            if restored != original:
                raise ValueError('scientific replay differs from archived receipt')
            result.update(state='RESTORED_REPLAY_MATCH',
                          archive_bytes=len(raw),
                          replay_receipt_sha256=restored['receipt_sha256'],
                          decoded_cycles=restored['decoded_cycles'],
                          catalogue_cycles=restored['catalogue_cycles'],
                          sequence_native_complete=restored['sequence_native_complete'])
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        if isinstance(exc, ValueError):
            result['reason'] = str(exc)[:160]
    result['finished_utc'] = utc_now()
    result['receipt_sha256'] = archive.sha(archive.canonical(result))
    # Exclusive publication, no replacing earlier receipts. Flush file and directory
    # on POSIX; this does not certify external storage durability.
    name = started.replace(':','').replace('+','_')+'-'+uuid.uuid4().hex+'.json'
    with tempfile.TemporaryDirectory(prefix='.li-journal-', dir=journal) as tmp:
        staged = Path(tmp)/'receipt.json'
        fd = os.open(staged, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(archive.canonical(result)+b'\n')
            f.flush()
            os.fsync(f.fileno())
        os.link(staged, journal/name)
        if os.name == 'posix':
            fd = os.open(journal, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot', type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--journal', required=True, type=Path)
    a = p.parse_args()
    result = restore_check(a.snapshot, a.sha256, a.journal)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result['state']=='RESTORED_REPLAY_MATCH' else 2


if __name__ == '__main__':
    raise SystemExit(main())
