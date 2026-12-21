"""Bounded UTC scheduler for one dedicated persistent Linux host.

Disabled unless both explicit deployment and cutover switches are set.
No public server, no credential logging, no automatic promotion.
"""
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import li_cloud_runtime as rt
import li_gap_recovery as gap

MAX_SECONDS=45*60
MIN_FREE=2_000_000_000


def slot(now):
    if now.utcoffset() is None:
        raise ValueError('aware clock required')
    return (now.astimezone(timezone.utc)-timedelta(minutes=8)).replace(minute=8,second=0,microsecond=0)


def eligible(now,epoch,end,last):
    tick=slot(now)
    # Start only in minutes 08..14, leaving the full hard deadline before next maturity.
    return (8<=now.astimezone(timezone.utc).minute<=14 and
            epoch+gap.HOUR<=tick<=end+timedelta(minutes=8) and (last is None or tick>last))


def command(state,anchors,epoch):
    return [sys.executable,str(Path(__file__).with_name('li_cloud_runtime.py')),
            '--state-root',str(state),'--anchor-root',str(anchors),
            '--cutover-utc',epoch.isoformat(),'--execute']


def launch(args,env):
    # A separate session bounds descendants even when the SDK blocks.
    child=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    try:
        return child.wait(timeout=MAX_SECONDS)
    except subprocess.TimeoutExpired:
        return 124
    finally:
        if child.poll() is None:
            try:os.killpg(child.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:pass
            try:os.killpg(child.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            child.wait()


def main():
    os.umask(0o077)
    def stop(signum,frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    # Provisioned worker starts harmlessly until an explicit cutover is approved.
    if os.environ.get('LI_CLOUD_WORKER_APPROVED')!='yes' or os.environ.get('LI_CUTOVER_CONFIRMED')!='yes':
        print('WORKER_DISABLED',flush=True)
        while True:time.sleep(300)
    try:
        mount=Path('/var/data')
        rt.require(mount.is_mount(),'persistent disk required')
        epoch=gap.utc_hour(os.environ['LI_CUTOVER_UTC'])
        end=gap.utc_hour(os.environ['LI_TRIAL_END_UTC'])
        rt.require(0<end-epoch<=timedelta(days=7),'trial bound must be 1..168 hours')
        for key in ('EUMDAC_USER','EUMDAC_PW','GDRIVE_CLIENT_ID','GDRIVE_CLIENT_SECRET',
                    'GDRIVE_REFRESH_TOKEN','GDRIVE_FOLDER_ID','LI_EXPECTED_DRIVE_ROOT_ID'):
            rt.require(bool(os.environ.get(key)),'required secret missing')
        state=mount/'li-state';anchors=mount/'li-anchors';home=mount/'li-home'
        for root in (state,anchors,home):
            root.mkdir(mode=0o700,exist_ok=True);rt.private_dir(root)
        env=dict(os.environ,HOME=str(home))
        last=None
        while True:
            now=datetime.now(timezone.utc)
            if eligible(now,epoch,end,last):
                last=slot(now)
                st=os.statvfs(mount)
                if st.f_bavail*st.f_frsize<MIN_FREE:
                    print('WORKER_DISK_LOW',flush=True)
                else:
                    status=launch(command(state,anchors,epoch),env)
                    print(f'WORKER_TICK_EXIT {status}',flush=True)
            time.sleep(20)
    except Exception as exc:
        print('WORKER_CONFIGURATION_BLOCKED '+type(exc).__name__,flush=True)
        return 2


if __name__=='__main__':raise SystemExit(main())
