"""Build and validate a reversible owner-local launchd migration. Preview only by default."""
import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import fcntl

LABEL = 'org.meteoportinatx.li-hourly'
CTL = '/bin/launchctl'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def preview(raw, script, drive):
    cfg = plistlib.loads(raw)
    require(cfg.get('Label') == LABEL and cfg.get('StartCalendarInterval') == {'Minute': 8}
            and cfg.get('RunAtLoad') is False and not cfg.get('KeepAlive')
            and not any(k in cfg for k in ('StartInterval','WatchPaths','QueueDirectories','StartOnMount','MachServices','Sockets')),
            'unexpected original schedule')
    args = cfg.get('ProgramArguments', [])
    require(len(args) == 4 and args[1].endswith('/scripts/geo_obs_li_hourly.py')
            and args[-1] == '--live', 'not original V1')
    python, original, root = map(Path, args[:3])
    runner = original.parent.parent
    script, drive = Path(script), Path(drive)
    require(all(p.is_absolute() for p in (python, original, root, script, drive)),
            'absolute paths required')
    require(python.is_file() and original.is_file() and script.is_file()
            and script.name == 'li_tick_v21.py' and root.is_dir() and drive.is_dir(),
            'required path unavailable')
    root, drive = root.resolve(), drive.resolve()
    require(root != drive and root not in drive.parents and drive not in root.parents,
            'separate private mirror required')
    cfg['ProgramArguments'] = [str(python), str(script), '--runner', str(runner),
                               '--root', str(root), '--hours', '24',
                               '--drive-dir', str(drive), '--execute']
    return plistlib.dumps(cfg, sort_keys=True)


def call(*args, check=True):
    return subprocess.run([CTL,*args], capture_output=True, text=True, check=check, timeout=30)


def atomic_write(path, data, mode=0o600):
    fd, tmp = tempfile.mkstemp(prefix='.li-agent-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchmod(f.fileno(), mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def assert_idle(domain, now):
    require(15 <= now.minute <= 50, 'switch only during minutes 15..50')
    status = call('print', domain+'/'+LABEL).stdout
    require(not re.search(r'^\s*pid\s*=\s*\d+',status,re.M) and
            bool(re.search(r'^\s*state\s*=\s*not running\s*$',status,re.M)),
            'agent not demonstrably idle; no switch')


def swap(path, before, after, root):
    require(sys.platform == 'darwin', 'macOS required for installation')
    require(not path.is_symlink() and path.read_bytes() == before, 'active plist changed')
    domain = f'gui/{os.getuid()}'
    with ExitStack() as stack:
        for name in ('tick.lock','hourly.lock'):
            lock = stack.enter_context((root/name).open('a'))
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert_idle(domain,datetime.now())
        require(path.read_bytes() == before, 'active plist changed')
        call('bootout',domain+'/'+LABEL)
        try:
            atomic_write(path,after)
            call('bootstrap',domain,str(path))
            call('print',domain+'/'+LABEL)
        except (OSError,ValueError,subprocess.SubprocessError):
            call('bootout',domain+'/'+LABEL,check=False)
            atomic_write(path,before)
            call('bootstrap',domain,str(path))
            call('print',domain+'/'+LABEL)
            raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--existing',type=Path,default=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist')
    p.add_argument('--drive-dir',type=Path)
    p.add_argument('--script',type=Path,default=Path(__file__).absolute().with_name('li_tick_v21.py'))
    p.add_argument('--activate',action='store_true')
    p.add_argument('--rollback',action='store_true')
    a=p.parse_args()
    require(not (a.activate and a.rollback),'choose one operation')
    path=a.existing.expanduser().absolute()
    require(path==Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist' and not path.is_symlink(),
            'only the expected user agent is supported')
    raw=path.read_bytes()
    active=plistlib.loads(raw)
    require(active.get('Label')==LABEL,'unexpected label')
    backup=path.with_suffix('.plist.v1-original')
    if a.rollback:
        require(not backup.is_symlink() and backup.is_file(),'V1 backup missing')
        original=backup.read_bytes()
        args=plistlib.loads(original)['ProgramArguments']
        require(len(args)==4 and args[1].endswith('/scripts/geo_obs_li_hourly.py')
                and args[-1]=='--live','invalid V1 backup')
        current=active.get('ProgramArguments',[])
        require(len(current)>4 and current[1].endswith('/li_tick_v21.py'),'V2.1 not active')
        swap(path,raw,original,Path(args[2]))
        print('V1_RESTORED')
        return
    require(a.drive_dir is not None,'explicit Drive folder required')
    proposed=preview(raw,a.script.absolute(),a.drive_dir.expanduser().absolute())
    if not a.activate:
        print(json.dumps({'state':'PREVIEW_ONLY','label':LABEL,'old':active['ProgramArguments'],
                          'new':plistlib.loads(proposed)['ProgramArguments'],
                          'original_sha256':hashlib.sha256(raw).hexdigest(),
                          'recurring_restore_verified':False},indent=2))
        return
    require(sys.platform=='darwin','macOS required for installation')
    args=active['ProgramArguments']
    # Use the same candidate environment, without requesting provider data.
    subprocess.run([args[0],'-c',
        'import sys; sys.path.insert(0,sys.argv[1]); import li_tick_v21 as v; v.preflight()',
        str(a.script.absolute().parent)],check=True,timeout=30)
    require(not backup.is_symlink(),'unsafe backup path')
    if backup.exists():
        require(backup.read_bytes()==raw,'existing V1 backup differs')
    else:
        with backup.open('xb') as f:
            os.fchmod(f.fileno(),0o600)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
    swap(path,raw,proposed,Path(args[2]))
    print(json.dumps({'state':'V21_REGISTERED_NOT_YET_CERTIFIED','backup':str(backup),
                      'backup_sha256':hashlib.sha256(raw).hexdigest(),
                      'recurring_restore_verified':False,'operational':False},indent=2))


if __name__=='__main__':
    main()
