#!/usr/bin/env python3
"""Restore an exact, previously tested ALP dashboard ZIP into an offline site."""
import argparse
import hashlib
import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path

FILES = ('index.html', 'alp_3d.js', 'alp-data.json', 'alp-mesh.json', 'alp-dynamic.json')
LIMIT = 64 * 1024 * 1024


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect(raw, expected):
    if not re.fullmatch(r'[0-9a-f]{64}', expected) or digest(raw) != expected:
        raise ValueError('artifact SHA-256 mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = z.infolist()
        names = [e.filename for e in entries]
        if len(names) != len(set(names)) or sum(e.file_size for e in entries) > LIMIT:
            raise ValueError('duplicate or oversized archive')
        required = {'site/' + name for name in FILES}
        allowed = required | {'alp-390.png', 'alp-1280.png', 'site/'}
        if not required <= set(names) <= allowed or z.testzip() is not None:
            raise ValueError('invalid preview archive')
        files = {name: z.read('site/' + name) for name in FILES}
    d, m, w = (json.loads(files[k]) for k in ('alp-data.json', 'alp-mesh.json', 'alp-dynamic.json'))
    if (d.get('schema') != 'alp-dashboard/1' or d.get('mode') != 'historical_experimental'
            or d.get('official_status') is not None or d.get('operational_graph_ready') is not False
            or m.get('schema') != 'alp-mesh/1' or m.get('operational_graph_ready') is not False
            or w.get('schema') != 'alp-dynamic/1' or w.get('calibrated') is not False
            or w.get('opening_probability') is not None or w.get('actual_production') is not None):
        raise ValueError('unexpected release semantics')
    dh, mh, wh = (x['source_sha256'] for x in (d, m, w))
    checks = [(mh['terrain'], dh['terrain']), (wh['mesh'], digest(files['alp-mesh.json'])),
              (wh['forecast'], dh['forecast']), (wh['micro'], dh['microclimate']),
              (wh['topology'], dh['topology'])]
    if any(a != b or not re.fullmatch(r'[0-9a-f]{64}', a) for a, b in checks):
        raise ValueError('inconsistent release lineage')
    f = d['nwp_snapshot']
    if (f.get('schema') != 'alp-forecast/1' or f.get('calibrated') is not False
            or f.get('opening_probability') is not None or f.get('actual_production') is not None
            or f['source_sha256']['microclimate'] != dh['microclimate']
            or f['hours'] != 240 or len(w['axis']) != 240
            or w['axis'][0] != f['first_hour_utc'] or w['axis'][-1] != f['last_hour_utc']):
        raise ValueError('forecast contract mismatch')
    if len(m['elevation_m']) != m['nx'] * m['ny'] or m['step_m'] != 60:
        raise ValueError('mesh dimension mismatch')
    ids = {(p['kind'], p['id']) for p in d['profiles']}
    mids = {(p['kind'], p['id']) for p in m['paths']}
    if len(ids) != len(d['profiles']) or len(mids) != len(m['paths']) or ids != mids:
        raise ValueError('mesh path identity mismatch')
    if set(w['domains']) != {i for k, i in ids if k == 'piste'}:
        raise ValueError('dynamic piste identity mismatch')
    receipt = {'schema': 'alp-preview-restore/1', 'artifact_sha256': expected,
               'site_sha256': {k: digest(v) for k, v in files.items()},
               'profiles': len(ids), 'vertices': len(m['elevation_m']), 'hours': len(w['axis']),
               'forecast_generated_at': f['generated_at'], 'operational_release_ready': False,
               'scope': 'exact historical preview; not raw-data regeneration or scientific validation'}
    return files, receipt


def restore(source, expected, dest):
    files, receipt = inspect(source.read_bytes(), expected)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix='.alp-restore-', dir=dest.parent))
    try:
        for name, raw in files.items():
            (temp / name).write_bytes(raw)
        (temp / 'RECEIPT.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        temp.rename(dest)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact', type=Path)
    p.add_argument('--sha256', required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(restore(a.artifact, a.sha256, a.out)))


if __name__ == '__main__':
    main()
