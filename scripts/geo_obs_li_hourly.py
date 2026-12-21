"""One private hourly LI capture. Explicit live mode; no scheduler or Drive sync."""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import geo_obs_li_archive as archive
import geo_obs_li_restore_check as restore

ENDPOINT = 'https://api.eumetsat.int/data/search-products/2.0.0/os'
MAX_META = 8 * 1024**2


def window(now):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('aware timestamp required')
    # Five minute maturity allowance, not a measured completeness threshold.
    end = (now.astimezone(timezone.utc) - timedelta(minutes=5)).replace(minute=0, second=0, microsecond=0)
    return end - timedelta(hours=1), end


def url_for(start, end):
    if (end-start).total_seconds() != 3600:
        raise ValueError('one hour only')
    def iso(t):
        if t.utcoffset() != timedelta(0):
            raise ValueError('UTC required')
        return t.strftime('%Y-%m-%dT%H:%M:%SZ')
    return ENDPOINT + '?' + urlencode({'pi':'EO:EUM:DAT:0691','format':'json',
        'dtstart':iso(start),'dtend':iso(end),'c':100})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_metadata(url):
    if not url.startswith(ENDPOINT+'?'):
        raise ValueError('endpoint not allowed')
    req = Request(url, headers={'Accept':'application/json','User-Agent':'MeteoPortinatx-research/0.8'})
    with build_opener(NoRedirect()).open(req, timeout=20) as res:
        if res.status != 200:
            raise ValueError('HTTP status')
        raw = res.read(MAX_META+1)
    if not 0 < len(raw) <= MAX_META:
        raise ValueError('metadata cap')
    return raw


def acquire(cat, native):
    # Exact same acquisition wrapper as #679; never read token files.
    cmd = [sys.executable, str(Path(__file__).with_name('geo_obs_li_acquire.py')),
           str(cat), str(native), '--execute']
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=1350, check=False)
    return p.returncode


def write_once(path, raw):
    # Private, append-only atomic publication; POSIX same-filesystem hard link.
    with tempfile.TemporaryDirectory(prefix='.hourly-', dir=path.parent) as tmp:
        staged = Path(tmp)/'entry'
        fd = os.open(staged, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.link(staged, path)
        if os.name == 'posix':
            fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def run(root, *, catalogue_path=None, live=False, now=None, fetch=fetch_metadata,
        download=acquire):
    if live == (catalogue_path is not None):
        raise ValueError('choose exactly one input: local catalogue or live')
    # flock is released even after an interrupted process. No network filesystems promised.
    import fcntl
    root = archive.private_path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    native = root/'native'
    native.mkdir(mode=0o700, exist_ok=True)
    with (root/'hourly.lock').open('a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB)
        return _locked_run(root, native, catalogue_path, live, now, fetch, download)


def _locked_run(root, native, catalogue_path, live, now, fetch, download):
    from geo_obs_li_sequence import catalogue, replay
    started = restore.utc_now()
    run_dir = root/('capture-'+uuid.uuid4().hex)
    run_dir.mkdir(mode=0o700)
    result = {'schema':'li-hourly-attempt-v1','started_utc':started,
              'mode':'LIVE_EXPLICIT' if live else 'LOCAL_REPLAY',
              'state':'UNKNOWN','provider_auth_verified':False,
              'operational':False,'ledger_eligible':False,
              'drive_persisted':False,'recurring_restore_verified':False,
              'schedule_installed':False,'acquisition_attempted':False}
    try:
        cat_path = run_dir/'catalogue.original'
        if live:
            start,end = window(now or datetime.now(timezone.utc))
            result.update(query_start=start.isoformat(),query_end=end.isoformat())
            raw = fetch(url_for(start,end))
        else:
            raw = archive.read_bounded(archive.private_path(catalogue_path), MAX_META)
        if not isinstance(raw,bytes) or not 0 < len(raw) <= MAX_META:
            raise ValueError('metadata cap')
        write_once(cat_path,raw)
        result['catalogue_sha256'] = archive.sha(raw)
        plan = catalogue(raw)
        result.update(catalogue_cycles=len(plan['products']),
                      query_start=plan['query_start'],query_end=plan['query_end'])
        if live:
            if (plan['query_start'],plan['query_end']) != (start.isoformat(),end.isoformat()):
                raise ValueError('unexpected catalogue query interval')
            result['acquisition_attempted'] = True
            try:
                result['acquisition_exit_code'] = download(cat_path,native)
            except Exception as exc:
                # Preserve whatever has already arrived and perform the replay.
                result['acquisition_error_type'] = type(exc).__name__
        report = replay(raw,native)
        replay_path = run_dir/'replay.json'
        write_once(replay_path,archive.canonical(report))
        result.update(decoded_cycles=report['decoded_cycles'],
                      sequence_native_complete=report['sequence_native_complete'],
                      replay_receipt_sha256=report['receipt_sha256'])
        snap = run_dir/'snapshot.zip'
        checked = archive.capture(cat_path,replay_path,native,snap)
        result['snapshot_sha256'] = checked['archive_sha256']
        restored = restore.restore_check(snap,checked['archive_sha256'],run_dir/'restore-journal')
        result['restore_receipt_sha256'] = restored['receipt_sha256']
        if restored['state'] != 'RESTORED_REPLAY_MATCH':
            raise ValueError('restore or replay mismatch')
        # Never treat a successful partial restore as proof of all expected observations.
        result['state'] = ('CAPTURE_RESTORED_COMPLETE' if report['sequence_native_complete']
                           else 'CAPTURE_RESTORED_PARTIAL' if report['decoded_cycles'] else 'CAPTURE_RESTORED_NO_DECODED_DATA')
    except Exception as exc:
        result['error_type'] = type(exc).__name__
    result['finished_utc'] = restore.utc_now()
    result['receipt_sha256'] = archive.sha(archive.canonical(result))
    write_once(run_dir/'hourly-receipt.json',archive.canonical(result)+b'\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument('--catalogue',type=Path)
    m.add_argument('--live',action='store_true')
    a = p.parse_args()
    result = run(a.private_root,catalogue_path=a.catalogue,live=a.live)
    print(json.dumps(result,indent=2,allow_nan=False))
    return 0 if result['state']=='CAPTURE_RESTORED_COMPLETE' else 2


if __name__ == '__main__':
    raise SystemExit(main())
