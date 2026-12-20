#!/usr/bin/env python3
"""Reproducible SHA-256 file list, excluding itself, secrets and runtime output.

#258: the manifest is generated at build time and published with each build; it is no
longer committed (a versioned derived file caused about one reconciliation commit per PR
and adds nothing over git's own content hashes).

Usage: `python scripts/integrity.py --emit site/SHA256SUMS.txt` (build: publish the list)
       `python scripts/integrity.py --check` (CI: deterministic list; if a committed
        SHA256SUMS.txt still exists, e.g. on an older branch, it must match the tree)
       `python scripts/integrity.py --write` (writes the ignored local SHA256SUMS.txt)
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'SHA256SUMS.txt'
TRACK = ('.github/workflows/', '.codex/agents/', '.codex/nexus/', 'docs/', 'scripts/', 'src/', 'tests/')
TOP = {'lab/v07/asi.js', '.gitignore', '.codex/config.toml', 'README.md', 'STATUS.md', 'RELEASE_STATUS.json', 'render.yaml'}
IGNORE = {'__pycache__', '.pytest_cache', '.git', 'dist', 'site', 'portinatx_state', 'backend_state', 'build'}


SECRET_PATTERNS = ('.env', '.key', '.pem', 'config.env', 'state.json', 'credentials.json', '.p12')


def _git(*args):
    import subprocess
    try:
        res = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True)
    except OSError:
        return None
    return res if res.returncode == 0 else None


def _in_scope(name):
    return (name in TOP or name.startswith(TRACK)) and name != 'SHA256SUMS.txt' \
        and not name.endswith(('.pyc', '.pyo')) and not any(p in IGNORE for p in name.split('/'))


def source_paths():
    """Archivos versionados del alcance (git ls-files): la lista describe exactamente el
    código fuente del commit, nunca archivos locales sin versionar ni ignorados (#258)."""
    res = _git('ls-files', '-z')
    if res is not None:
        for name in sorted(n for n in res.stdout.split('\0') if n):
            path = ROOT / name
            if _in_scope(name) and path.is_file():
                yield path, name
        return
    # Sin git (p. ej. un árbol exportado): mismo alcance recorriendo el disco.
    for path in ROOT.rglob('*'):
        if not path.is_file() or any(p in IGNORE or p.startswith('.part-') for p in path.relative_to(ROOT).parts):
            continue
        name = path.relative_to(ROOT).as_posix()
        if _in_scope(name):
            yield path, name


def secret_like(names):
    return sorted(n for n in names if n.rsplit('/', 1)[-1].endswith(SECRET_PATTERNS)
                  or n.rsplit('/', 1)[-1] in SECRET_PATTERNS)


def dirty_sources():
    """Archivos del alcance modificados en el árbol de trabajo (un paso de build no debe
    cambiar la fuente que se publica)."""
    res = _git('status', '--porcelain', '--untracked-files=no')
    if res is None:
        return []
    return sorted(line[3:] for line in res.stdout.splitlines() if _in_scope(line[3:]))


def manifest_text():
    return ''.join(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}\n'
                   for path, rel in sorted(source_paths(), key=lambda pair: pair[1]))


def manifest_problems(current, expected):
    """Explain malformed, duplicate, missing, changed and noncanonical entries."""
    def parse(text):
        entries = {}
        counts = Counter()
        invalid = []
        for number, line in enumerate(text.splitlines(), 1):
            digest, sep, path = line.partition('  ')
            if not sep or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest) or not path:
                invalid.append(number)
                continue
            counts[path] += 1
            entries[path] = digest
        return entries, counts, invalid

    old, counts, invalid = parse(current)
    new, _, _ = parse(expected)
    problems = []
    problems.extend(f'invalid line {n}' for n in invalid)
    problems.extend(f'duplicate: {p}' for p in sorted(counts) if counts[p] > 1)
    problems.extend(f'missing: {p}' for p in sorted(new.keys() - old.keys()))
    problems.extend(f'unexpected: {p}' for p in sorted(old.keys() - new.keys()))
    problems.extend(f'changed: {p}' for p in sorted(old.keys() & new.keys()) if old[p] != new[p])
    if not problems and current != expected:
        problems.append('noncanonical ordering or line endings')
    return problems


def _tracked(path):
    """True si git versiona el archivo; sin git, una copia local nunca hace fallar el CI."""
    return _git('ls-files', '--error-unmatch', path.name) is not None


def main(argv=None):
    ap = argparse.ArgumentParser()
    x = ap.add_mutually_exclusive_group(required=True)
    x.add_argument('--check', action='store_true')
    x.add_argument('--write', action='store_true')
    x.add_argument('--emit', type=Path, metavar='PATH', help='write the list to PATH (build output)')
    ap.add_argument('--require-clean', action='store_true',
                    help='with --emit: fail if any tracked source was modified during the build')
    args = ap.parse_args(argv)
    expected = manifest_text()
    names = [line.split('  ', 1)[1] for line in expected.splitlines()]
    leaked = secret_like(names)
    if leaked:
        print('Tracked files that look like secrets: ' + ', '.join(leaked[:10]), file=sys.stderr)
        return 1
    if args.emit:
        dirty = dirty_sources()
        if args.require_clean and dirty:
            print('Build modified tracked sources: ' + ', '.join(dirty[:10]), file=sys.stderr)
            return 1
        import json
        import os
        args.emit.parent.mkdir(parents=True, exist_ok=True)
        args.emit.write_text(expected, encoding='utf-8')
        head = _git('rev-parse', 'HEAD')
        meta = {'commit': os.environ.get('GITHUB_SHA') or (head.stdout.strip() if head else None),
                'entries': len(names), 'list': args.emit.name, 'scope': 'git ls-files', 'dirty': dirty}
        args.emit.with_name(args.emit.stem + '.source.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
        print(f'Emitted {len(names)} integrity entries to {args.emit} (commit {meta["commit"]})')
        return 0
    if args.write:
        MANIFEST.write_text(expected,encoding='utf-8')
        print(f'Wrote {len(expected.splitlines())} integrity entries')
        return 0
    if not MANIFEST.exists() or not _tracked(MANIFEST):
        again = manifest_text()
        if again != expected or not expected:
            print('SHA256 integrity list is not deterministic or empty', file=sys.stderr)
            return 1
        print(f'PASS: {len(expected.splitlines())} SHA-256 entries of tracked sources, no secret-like '
              'tracked files; the list is published with each build, not committed (#258)')
        return 0
    current = MANIFEST.read_text(encoding='utf-8')
    if current != expected:
        problems = manifest_problems(current, expected)
        print('SHA256 integrity mismatch:', ', '.join(problems[:20]),file=sys.stderr)
        return 1
    print(f'PASS: {len(expected.splitlines())} SHA-256 files match current tree')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
