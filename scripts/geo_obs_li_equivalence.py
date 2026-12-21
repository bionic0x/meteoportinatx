"""Independent LI portability diagnostic; strict restore is unchanged."""
import argparse
import io
import json
import math
import re
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import geo_obs_li_archive as archive

TOLERANCE_M = 1e-6


def compare(original, restored):
    """Require both canonical hashes; allow only one named float per product."""
    def body(r):
        data = dict(r)
        given = data.pop('receipt_sha256')
        archive.require(given == archive.sha(archive.canonical(data)), 'invalid replay hash')
        archive.require(data['operational'] is False and data['ledger_eligible'] is False,
                        'unexpected promotion')
        return data

    a, b = body(original), body(restored)
    pa, pb = a.pop('products'), b.pop('products')
    archive.require(isinstance(pa, list) and isinstance(pb, list) and
                    0 < len(pa) == len(pb) <= archive.MAX_PRODUCTS, 'product count')
    archive.require(archive.canonical(a) == archive.canonical(b), 'non-distance replay difference')
    changes = []
    for i, (x, y) in enumerate(zip(pa, pb)):
        x, y = dict(x), dict(y)
        if archive.canonical(x) == archive.canonical(y):
            continue
        archive.require(x.get('state') == y.get('state') == 'NATIVE_DIAGNOSTIC_ONLY', 'non-native difference')
        u, v = x.pop('nearest_all_rows_m'), y.pop('nearest_all_rows_m')
        archive.require(archive.canonical(x) == archive.canonical(y), 'non-distance product difference')
        archive.require(type(u) is float and type(v) is float and
                        math.isfinite(u) and math.isfinite(v) and min(u, v) >= 0 and
                        abs(u-v) <= TOLERANCE_M, 'distance mismatch')
        changes.append(dict(product_index=i, product=x['product'], field='nearest_all_rows_m',
                            original_m=u, replay_m=v, absolute_difference_m=abs(u-v)))
    exact = archive.canonical(original) == archive.canonical(restored)
    return dict(state='STRICT_REPLAY_MATCH' if exact else 'NUMERIC_EQUIVALENCE_ONLY',
                original_replay_sha256=original['receipt_sha256'],
                independent_replay_sha256=restored['receipt_sha256'],
                strict_match=exact, absolute_tolerance_m=TOLERANCE_M,
                distance_differences=changes,
                max_absolute_difference_m=max((x['absolute_difference_m'] for x in changes), default=0.0),
                operational=False, ledger_eligible=False, recurring_restore_verified=False)


def audit(snapshot, expected_sha, replay=None):
    snapshot = archive.private_path(snapshot)
    archive.require(bool(re.fullmatch(r'[0-9a-f]{64}', expected_sha)), 'external SHA256 required')
    raw = archive.read_bounded(snapshot, archive.MAX_TOTAL)
    archive.require(archive.sha(raw) == expected_sha, 'external SHA256 mismatch')
    with tempfile.TemporaryDirectory(prefix='li-equivalence-') as tmp:
        root = Path(tmp)
        staged = root/'source.zip'
        staged.write_bytes(raw)
        checked = archive.verify(staged)
        archive.require(checked['archive_sha256'] == expected_sha, 'staged SHA mismatch')
        native = root/'native'
        native.mkdir(mode=0o700)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            cat = z.read('catalogue.original')
            original = archive.strict_json(z.read('replay.json'))
            for name in checked['manifest']['files']:
                if name.startswith('native/'):
                    with (native/Path(name).name).open('xb') as f:
                        f.write(z.read(name))
        if replay is None:
            from geo_obs_li_sequence import replay
        restored = replay(cat, native)
        # Independently bind every reported native identity to the restored bytes.
        archive.receipt(archive.canonical(restored), cat)
        result = compare(original, restored)
    result.update(schema='li-portability-diagnostic-v1', archive_sha256=expected_sha,
                  archive_bytes=len(raw), decoded_cycles=original['decoded_cycles'],
                  catalogue_cycles=original['catalogue_cycles'],
                  sequence_native_complete=original['sequence_native_complete'])
    result['receipt_sha256'] = archive.sha(archive.canonical(result))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot', type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    result = audit(a.snapshot, a.sha256)
    with archive.private_path(a.out).open('x') as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
