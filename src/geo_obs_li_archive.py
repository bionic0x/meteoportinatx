"""Private LI replay snapshot and advisory cache policy; no network or deletion.

A hash checks consistency, not authenticity. A restore is a byte-level check,
not local sensor coverage or a recurrent backup certification.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAX_NATIVE = 16 * 1024**2
MAX_META = 8 * 1024**2
MAX_TOTAL = 128 * 1024**2
MAX_PRODUCTS = 7
PRODUCT = re.compile(r'W_XX-EUMETSAT-Darmstadt,IMG\+SAT,MTI1\+LI-2-LFL--FD--x-x--ARC-x_C_EUMT_\d{14}_L2PF_OPE_\d{14}_\d{14}_N__O_\d{4}_0000')
HEX = re.compile(r'[0-9a-f]{64}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def strict_json(raw):
    def pairs(xs):
        d = {}
        for k, v in xs:
            require(k not in d, 'duplicate JSON key')
            d[k] = v
        return d
    def invalid(_):
        raise ValueError('nonfinite JSON')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def read_bounded(path, cap):
    require(path.is_file() and not path.is_symlink(), 'nonlocal or missing file')
    require(0 < path.stat().st_size <= cap, 'input size')
    with path.open('rb') as f:
        raw = f.read(cap + 1)
    require(0 < len(raw) <= cap, 'input size changed')
    return raw


def private_path(path):
    p = Path(path).resolve()
    root = Path(__file__).resolve().parents[1]
    if (root / '.git').exists():
        require(p != root and root not in p.parents, 'private files outside checkout')
    return p


def receipt(raw, cat):
    r = strict_json(raw)
    body = dict(r)
    given = body.pop('receipt_sha256')
    require(given == sha(canonical(body)), 'replay canonical hash mismatch')
    require(r['catalogue_sha256'] == sha(cat), 'catalogue mismatch')
    require(r['operational'] is False and r['ledger_eligible'] is False,
            'unexpected promotion')
    rows = r['products']
    require(isinstance(rows, list) and 0 < len(rows) <= MAX_PRODUCTS and
            r['catalogue_cycles'] == len(rows), 'product count')
    seen = set()
    for p in rows:
        n = p['product']
        require(isinstance(n, str) and PRODUCT.fullmatch(n) and n not in seen,
                'product identity')
        seen.add(n)
        require(p['state'] in ('NATIVE_DIAGNOSTIC_ONLY', 'UNKNOWN', 'MISSING_NOT_ZERO'), 'state')
    require(r['decoded_cycles'] == sum(p['state'] == 'NATIVE_DIAGNOSTIC_ONLY' for p in rows), 'decoded count')
    return r


def validate_payload(files):
    require('catalogue.original' in files and 'replay.json' in files, 'missing replay metadata')
    r = receipt(files['replay.json'], files['catalogue.original'])
    expected = {'catalogue.original', 'replay.json'}
    for p in r['products']:
        n = 'native/' + p['product'] + '.zip'
        if p['state'] == 'MISSING_NOT_ZERO':
            require(n not in files, 'stale missing status: rerun replay')
        elif p['state'] == 'NATIVE_DIAGNOSTIC_ONLY':
            require(n in files and sha(files[n]) == p['sha256'] and
                    hashlib.md5(files[n]).hexdigest() == p['md5'] and
                    len(files[n]) == p['bytes'], 'native identity mismatch')
            expected.add(n)
        elif n in files:
            # Keep even a failed product, but never upgrade its status.
            expected.add(n)
    require(set(files) == expected, 'unexpected payload')
    return r


def describe(files):
    r = validate_payload(files)
    return {'schema': 'li-private-snapshot-v1',
            'replay_receipt_sha256': r['receipt_sha256'],
            'decoded_cycles': r['decoded_cycles'], 'catalogue_cycles': r['catalogue_cycles'],
            'sequence_native_complete': r['sequence_native_complete'],
            'files': {n: {'bytes': len(v), 'sha256': sha(v)} for n, v in sorted(files.items())},
            'operational': False, 'recurring_restore_verified': False}


def verify(path):
    raw = read_bounded(Path(path), MAX_TOTAL)
    with zipfile.ZipFile(Path(path)) as z:
        entries = z.infolist()
        names = [i.filename for i in entries]
        require(len(names) <= MAX_PRODUCTS + 3 and len(set(names)) == len(names), 'archive entries')
        require(sum(i.file_size for i in entries) <= MAX_TOTAL, 'archive cap')
        for i in entries:
            n = i.filename
            require(n in ('manifest.json', 'catalogue.original', 'replay.json') or
                    (n.startswith('native/') and n.endswith('.zip') and PRODUCT.fullmatch(n[7:-4])), 'entry identity')
            require(0 < i.file_size <= (MAX_NATIVE if n.startswith('native/') else MAX_META) and
                    not i.flag_bits & 1 and not stat.S_ISLNK(i.external_attr >> 16), 'entry bounds')
        require(z.testzip() is None, 'CRC mismatch')
        m = strict_json(z.read('manifest.json'))
        files = {n: z.read(n) for n in names if n != 'manifest.json'}
    require(m == describe(files), 'snapshot manifest mismatch')
    require(sha(read_bounded(Path(path), MAX_TOTAL)) == sha(raw), 'archive changed during verification')
    return {'archive_sha256': sha(raw), 'archive_bytes': len(raw), 'manifest': m, 'byte_restore_verified': True}


def capture(cat_path, replay_path, native_dir, output):
    cat_path, replay_path, native_dir, output = map(private_path, (cat_path, replay_path, native_dir, output))
    cat, report = read_bounded(cat_path, MAX_META), read_bounded(replay_path, MAX_META)
    r = receipt(report, cat)
    files = {'catalogue.original': cat, 'replay.json': report}
    for p in r['products']:
        n = p['product'] + '.zip'
        f = native_dir / n
        if f.exists() or f.is_symlink():
            files['native/' + n] = read_bounded(f, MAX_NATIVE)
    m = describe(files)
    payload = {**files, 'manifest.json': canonical(m)}
    require(sum(map(len, payload.values())) <= MAX_TOTAL, 'snapshot cap')
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.li-snapshot-', dir=output.parent) as tmp:
        staged = Path(tmp) / 'candidate.zip'
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_STORED) as z:
            for n, v in sorted(payload.items()):
                i = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0))
                i.external_attr = 0o100600 << 16
                z.writestr(i, v)
        checked = verify(staged)
        # Atomic no-overwrite publication on the same filesystem.
        os.chmod(staged, 0o600)
        os.link(staged, output)
    require(verify(output) == checked, 'published snapshot differs')
    return checked


def policy(now, sensing_end, decoded, expected, regime):
    """Advisory only. 90 min retention, FCI 30/10, LI 10; unknown != calm."""
    require(isinstance(now, datetime) and now.tzinfo is not None and
            now.utcoffset() is not None, 'aware now required')
    require(type(decoded) is int and type(expected) is int and 0 <= decoded <= expected <= 7 and expected > 0, 'coverage counts')
    require(regime in ('CALM', 'ALERT', 'UNKNOWN'), 'regime')
    age = None
    if sensing_end is not None:
        require(isinstance(sensing_end, datetime) and sensing_end.tzinfo is not None and sensing_end.utcoffset() is not None,
                'aware sensing end required')
        age = (now - sensing_end).total_seconds()
        require(age >= 0, 'future sensing end')
    require((decoded == 0) == (sensing_end is None), 'sensing/decoded mismatch')
    state = 'UNAVAILABLE' if decoded == 0 else ('PARTIAL' if decoded < expected else ('FRESH' if age <= 20*60 else 'DELAYED'))
    return {'transport_state': state, 'age_seconds': age,
            'hot_cache_candidate': age is not None and age <= 90*60,
            'fci_interval_minutes': 30 if regime == 'CALM' else 10,
            'li_interval_minutes': 10, 'archive_interval_minutes': 60,
            'no_eviction_without_verified_archive': True,
            'schedule_installed': False, 'operational': False,
            'local_coverage_verified': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='command', required=True)
    a = s.add_parser('capture'); a.add_argument('catalogue', type=Path); a.add_argument('replay', type=Path); a.add_argument('native_dir', type=Path); a.add_argument('output', type=Path)
    v = s.add_parser('verify'); v.add_argument('archive', type=Path)
    x = p.parse_args()
    result = capture(x.catalogue, x.replay, x.native_dir, x.output) if x.command == 'capture' else verify(private_path(x.archive))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
