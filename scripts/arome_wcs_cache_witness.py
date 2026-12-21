"""Immutable request-addressed WCS cache: no credentials or provider requests in replay."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile
from urllib.parse import urlsplit

from alp_radiation_preserve import download_original

PINS={
17443414391:(10457,"6e7d56ee4049b933d3d98737dcdd2da9d6d72c664a5e4a78b33e86288275840d","b4ba83ff4a51404578b11bf76a380b52975a5feeeadf442040cde03f12aeece5"),
17446193783:(42833,"d996abcd73e1ad37421fd0dd7a862fbc2dee055f2e4edbcb1d96ec787383c0fa","f304ee61ac53b44bc1b98c2fcdf122ddc23413f49229c05feed1973514eb7441"),
17445879947:(16158,"9e52676b564ed39a53624c0eb36ba1447696b5c6ac61d75296016b303687ccba","6b02e2f8a5a2d747d0b1eb08fe6b0cc942ec73a8442ce8d7494f17a81b0522a2"),
17448725825:(65718,"617491246c10c38d331ac918819f88eee28468b75e572e597f890db7d6c5de03","be7d00fd987d724d89773da5d5b4464bc36b1d6536914474eba1b560da0ff097"),
17448995277:(21886,"456075895fab8c69477eaba4c13c2e945152d73abeffc743ef50e342adb185b4","3d372690c00bf388035cf836f57d56dbb54a6d2929cfb489dead8be71976b0c2")
}
HOST="public-api.meteofrance.fr"
CYCLE="2026-12-20T12:00:00Z"

def digest(data):return sha256(data).hexdigest()

def request_key(url):
    u=urlsplit(url)
    if u.scheme!="https" or u.netloc!=HOST or not u.path.startswith("/public/arome/1.0/wcs/") or not u.path.endswith("/GetCoverage") or not u.query or u.fragment:raise ValueError("unapproved request")
    # Exact URL, including cycle, grid, subsets and format; no credential in URL.
    return digest(url.encode())

def identity(raw,n,h):
    if len(raw)!=n or digest(raw)!=h:raise ValueError("identity mismatch")
    return raw

def manifest_bytes(rows):return (json.dumps(rows,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def stage(root):
    root.mkdir(parents=True,exist_ok=False)
    (root/"objects").mkdir();(root/"originals").mkdir()
    rows={}
    for aid,(size,h,rh) in PINS.items():
        raw=identity(download_original(aid),size,h)
        (root/"originals"/f"{aid}.zip").write_bytes(raw)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.testzip() is not None or len(z.namelist())!=len(set(z.namelist())):raise ValueError("ZIP CRC/roster")
            rec=z.read("receipt.json")
            if digest(rec)!=rh:raise ValueError("receipt identity")
            d=json.loads(rec)
            if d["cycle"]!=CYCLE or d["captured"]!=len(d["rows"]):raise ValueError("capture contract")
            for r in d["rows"]:
                key=request_key(r["url"])
                b=identity(z.read(r["file"]),r["bytes"],r["sha256"])
                if key in rows:raise ValueError("duplicate exact request")
                path=root/"objects"/r["sha256"]
                if path.exists():identity(path.read_bytes(),r["bytes"],r["sha256"])
                else:path.write_bytes(b)
                rows[key]={"url":r["url"],"bytes":r["bytes"],"sha256":r["sha256"],"artifact":aid,"member":r["file"]}
    if len(rows)!=194:raise ValueError("request roster")
    raw=manifest_bytes(rows);(root/"manifest.json").write_bytes(raw)
    return digest(raw)

def restore(root,expected_manifest):
    raw=(root/"manifest.json").read_bytes()
    if digest(raw)!=expected_manifest:raise ValueError("manifest hash")
    rows=json.loads(raw)
    if len(rows)!=194:raise ValueError("request roster")
    expected={}
    for aid,(size,h,rh) in PINS.items():
        raw=identity((root/"originals"/f"{aid}.zip").read_bytes(),size,h)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if z.testzip() is not None:raise ValueError("CRC")
            rec=z.read("receipt.json")
            if digest(rec)!=rh:raise ValueError("receipt hash")
            for r in json.loads(rec)["rows"]:
                b=identity(z.read(r["file"]),r["bytes"],r["sha256"])
                k=request_key(r["url"])
                if k in expected:raise ValueError("duplicate")
                expected[k]={"url":r["url"],"bytes":len(b),"sha256":digest(b),"artifact":aid,"member":r["file"]}
    if rows!=expected:raise ValueError("cache manifest not derived from originals")
    for k,r in rows.items():
        if request_key(r["url"])!=k:raise ValueError("key")
        identity((root/"objects"/r["sha256"]).read_bytes(),r["bytes"],r["sha256"])
    return {"schema":"arome-wcs-cache-restore/1","cycle":CYCLE,"requests":len(rows),"objects":len({r["sha256"] for r in rows.values()}),"original_zip_count":len(PINS),"manifest_sha256":expected_manifest,"provider_requests":0,"artifact_downloads_in_restore":0,"calibrated":False,"recurring_drive_archive_verified":False}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=("stage","restore"));p.add_argument("--root",type=Path,required=True);p.add_argument("--manifest");p.add_argument("--out",type=Path)
    a=p.parse_args()
    if a.mode=="stage":
        h=stage(a.root);print(h)
    else:
        d=restore(a.root,a.manifest)
        raw=json.dumps(d,sort_keys=True,indent=2,allow_nan=False)+"\n"
        if a.out:a.out.write_text(raw)
        print(raw)
