"""Owner-local acquisition only; uses authenticated EUMDAC 4.0 CLI, no tokens logged.
Explicit --execute, no retries or implicit authentication. No server job.
"""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from geo_obs_li_sequence import catalogue, MAX_ZIP, require


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('catalogue',type=Path);p.add_argument('directory',type=Path);p.add_argument('--execute',action='store_true');args=p.parse_args()
    root=Path(__file__).resolve().parents[1];dest=args.directory.resolve()
    if (root/'.git').exists():require(all(x!=root and root not in x.parents for x in (dest,args.catalogue.resolve())),'private storage outside Git')
    require(args.catalogue.stat().st_size<=8*1024**2,'catalogue cap');plan=catalogue(args.catalogue.read_bytes())
    print(json.dumps({'products':[{'cycle':x['cycle'],'product':x['product']} for x in plan['products']],'execute':args.execute,'native_archive_cap_bytes':MAX_ZIP,'cap_is_post_download':True},indent=2))
    if not args.execute:return 0
    require(version('eumdac')=='4.0.0','EUMDAC 4.0.0 required');exe=shutil.which('eumdac');require(exe is not None,'EUMDAC CLI unavailable')
    dest.mkdir(mode=0o700,parents=True,exist_ok=True)
    def valid(p,x):return p.is_file() and 0<p.stat().st_size<=MAX_ZIP and hashlib.md5(p.read_bytes()).hexdigest()==x['md5']
    for x in plan['products']:
        final=dest/(x['product']+'.zip')
        if final.exists():
            require(valid(final,x),'existing archive differs; preserve it and use a new directory');print(x['cycle'],'EXISTING_VERIFIED');continue
        with tempfile.TemporaryDirectory(prefix='.li-stage-',dir=dest) as tmp:
            # CLI may refresh its own credentials; never read token files here.
            # No shell, no verbose output; timeout is per subprocess, not a byte transfer cap.
            result=subprocess.run([exe,'download','-y','-c','EO:EUM:DAT:0691','-p',x['product'],'-o',tmp],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=180,check=False)
            candidate=Path(tmp)/final.name
            require(result.returncode==0 and valid(candidate,x),'download failed or checksum/size mismatch; no retry')
            with final.open('xb') as f:
                with candidate.open('rb') as src:shutil.copyfileobj(src,f)
            require(valid(final,x),'post-copy mismatch');print(x['cycle'],'DOWNLOADED_MD5_VERIFIED')
    return 0

if __name__=='__main__':raise SystemExit(main())
