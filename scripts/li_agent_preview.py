"""Print proposed plist from an existing agent; never modify or register it."""
import argparse
import plistlib
from pathlib import Path

LABEL='org.meteoportinatx.li-hourly'


def preview(existing, drive=None):
    cfg=plistlib.loads(existing)
    if cfg.get('Label')!=LABEL or cfg.get('StartCalendarInterval')!={'Minute':8} or cfg.get('RunAtLoad') is not False:
        raise ValueError('unexpected original agent configuration')
    args=cfg.get('ProgramArguments',[])
    if len(args)!=4 or not args[1].endswith('/scripts/geo_obs_li_hourly.py') or args[-1]!='--live':
        raise ValueError('not the original LI agent')
    runner=Path(args[1]).parent.parent; root=Path(args[2]); python=Path(args[0]); script=Path(__file__).resolve().with_name('li_tick_v2.py')
    if not all(p.is_absolute() for p in (runner,root,python,script)) or not python.is_file() or not script.is_file():
        raise ValueError('expected absolute existing program paths')
    new=[str(python),str(script),'--runner',str(runner),'--root',str(root),'--hours','12','--execute']
    if drive is not None:
        dest=drive.expanduser().resolve();root=root.resolve()
        if not dest.is_dir() or dest==root or root in dest.parents or dest in root.parents:
            raise ValueError('choose separate existing private sync directory')
        new+=['--drive-dir',str(dest)]
    cfg['ProgramArguments']=new
    return plistlib.dumps(cfg)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--existing',type=Path,default=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist')
    p.add_argument('--drive-dir',type=Path)
    a=p.parse_args();print(preview(a.existing.read_bytes(),a.drive_dir).decode(),end='')

if __name__=='__main__':main()
