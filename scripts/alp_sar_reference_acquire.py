"""Acquire the frozen 30 October ALP reference candidate (catalog-only until execute)."""
import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import xml.etree.ElementTree as ET
import zipfile

PID = "4db3ef6a-7da1-4e6e-9142-4414071884f9"
SAFE = "S1D_IW_GRDH_1SDV_20261030T174626_20261030T174651_005248_009F87_B5F0.SAFE"
SIZE = 1759458367
MD5 = "5b5a5f16f5860de537ba2f2e198cdc48"
URL = f"https://download.dataspace.copernicus.eu/odata/v1/Products({PID})/$value"

def digest(file, algorithm):
    h = hashlib.new(algorithm)
    for chunk in iter(lambda: file.read(1024*1024), b""):
        h.update(chunk)
    return h.hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

def verify(path):
    with path.open("rb") as f:
        sha = digest(f, "sha256")
        f.seek(0)
        md5 = digest(f, "md5")
    require(path.stat().st_size == SIZE and md5 == MD5, "Catalog byte identity mismatch; preserve for investigation")
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        require(len(names)==len(set(names)), "Duplicate ZIP members")
        for i in infos:
            p = PurePosixPath(i.filename)
            require(not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
                    and not stat.S_ISLNK(i.external_attr >> 16), "Unsafe ZIP member")
        require(z.testzip() is None, "ZIP CRC mismatch")
        manifests = [n for n in names if n.endswith("/manifest.safe")]
        require(manifests == [SAFE + "/manifest.safe"], "Unexpected SAFE identity")
        root = ET.fromstring(z.read(manifests[0]))
        verified = []
        for obj in root.findall(".//{*}byteStream"):
            loc, ck = obj.find("{*}fileLocation"), obj.find("{*}checksum")
            require(loc is not None and ck is not None and ck.text, "Malformed manifest")
            rel = PurePosixPath(loc.attrib["href"])
            require(not rel.is_absolute() and ".." not in rel.parts, "Unsafe manifest path")
            require(ck.attrib.get("checksumName","").upper()=="MD5", "Unknown checksum")
            name = SAFE + "/" + str(rel)
            require(z.getinfo(name).file_size == int(obj.attrib["size"]), "Member size mismatch")
            with z.open(name) as f:
                require(digest(f,"md5")==ck.text.strip().lower(), "Member MD5 mismatch")
            verified.append(name)
        require(len(verified)==len(set(verified))==13, "Unexpected manifest object count")
        for pol in ("vv","vh"):
            require(any("/measurement/" in n and "-"+pol+"-" in n and n.endswith(".tiff") for n in verified), "Missing polarization")
    return dict(sha256=sha,md5=md5,bytes=path.stat().st_size,manifest_objects_verified=len(verified),crc_verified=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execute",action="store_true")
    args = parser.parse_args()
    plan = dict(id=PID,safe=SAFE,expected_bytes=SIZE,expected_md5=MD5,url=URL)
    print(json.dumps(plan,indent=2),flush=True)
    if not args.execute:
        return
    args.out.mkdir(parents=True,exist_ok=True)
    dest = args.out / (SAFE.removesuffix(".SAFE")+".zip")
    part = dest.with_suffix(".zip.part")
    receipt = args.out / "acquisition_receipt.json"
    manifest = args.out / "SHA256SUMS"
    require(not receipt.exists() and not manifest.exists(), "Original receipt preserved")
    require(not part.exists(), "Partial archive exists; preserve and inspect")
    if not dest.exists():
        import requests
        user = input("CDSE username: ")
        password = getpass.getpass("CDSE password: ")
        with requests.Session() as session:
            r = session.post("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
                data=dict(grant_type="password",client_id="cdse-public",username=user,password=password),timeout=60)
            del password
            r.raise_for_status()
            token = r.json()["access_token"]
            with session.get(URL,headers={"Authorization":"Bearer "+token},stream=True,timeout=(30,180)) as response:
                response.raise_for_status()
                total = 0
                with part.open("xb") as f:
                    for chunk in response.iter_content(1024*1024):
                        if chunk:
                            f.write(chunk)
                            total += len(chunk)
                            if total//(100*1024*1024) != (total-len(chunk))//(100*1024*1024):
                                print("Downloaded",total,"bytes",flush=True)
                            require(total <= SIZE, "Archive exceeds catalog length; partial preserved")
            result = verify(part)
            part.rename(dest)
    else:
        result = verify(dest)
    report = dict(schema="alp-sar-reference-acquisition-v1",created_utc=datetime.now(timezone.utc).isoformat(),
                  plan=plan,archive=dest.name,**result,snow_state_verified=False,operational=False,ledger_eligible=False)
    receipt.write_text(json.dumps(report,indent=2,allow_nan=False))
    with receipt.open("rb") as f:
        rsha = digest(f,"sha256")
    manifest.write_text(result["sha256"]+"  "+dest.name+"\n"+rsha+"  "+receipt.name+"\n")
    print("ALP_SAR_REFERENCE_COMPLETE")

if __name__=="__main__":
    main()
