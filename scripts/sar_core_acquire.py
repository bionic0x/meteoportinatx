#!/usr/bin/env python3
"""Experimental SAR-CORE incremental acquisition. No production writes."""
import argparse
import getpass
import hashlib
import json
import shutil
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from urllib.parse import quote

DATES = ("20261006", "20261018", "20261030")
ORBITS = (
    "S1C_OPER_AUX_POEORB_OPOD_20261026T070922_V20261005T225942_20261007T005942.EOF.zip",
    "S1C_OPER_AUX_POEORB_OPOD_20261107T070923_V20261017T225942_20261019T005942.EOF.zip",
    "S1C_OPER_AUX_POEORB_OPOD_20261119T070936_V20261029T225942_20261031T005942.EOF.zip",
)
VV_HASHES = dict(zip(DATES, (
    "550c90c11ba39297818f427689c442eb539a5fa84492cbaffc2cd689deefdbac",
    "a5ac43c4193e2340f3dbf298bb0e766eff14864c79d88e15b6c13c83ef281243",
    "ee57b64a4e0032c0b9ffd3e9536b374f5b3f616229f29a38df91d1e1a8e93ddb",
)))
CAT_HASH = "7ca227fd0ce1469e070502cbbed14889f7daa68fa6b76b0db47eafafac1ef914"

def digest(path, alg="sha256"):
    h = hashlib.new(alg)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def verified(path, size, md5):
    return path.is_file() and path.stat().st_size == size and digest(path, "md5") == md5

def manifest_objects(raw):
    root = ET.fromstring(raw)
    items = []
    for obj in root.findall(".//{*}dataObject"):
        bs = obj.find("{*}byteStream")
        if bs is None:
            continue
        loc = bs.find("{*}fileLocation")
        ck = bs.find("{*}checksum")
        require(loc is not None and ck is not None and ck.text, "Malformed manifest")
        path = PurePosixPath(loc.attrib["href"])
        require(not path.is_absolute() and ".." not in path.parts, "Unsafe manifest path")
        require(ck.attrib.get("checksumName", "").upper() == "MD5", "Unexpected checksum")
        items.append((str(path), int(bs.attrib["size"]), ck.text.strip().lower()))
    require(len(items) == 13 and len({i[0] for i in items}) == 13, "Unexpected manifest object count")
    return items

def atomic_copy(src, dst):
    require(not dst.exists() or digest(src) == digest(dst), "Existing destination differs: " + str(dst))
    if not dst.exists():
        part = dst.with_name(dst.name + ".part")
        require(not part.exists(), "Existing partial copy")
        shutil.copyfile(src, part)
        require(digest(src) == digest(part), "Copy checksum mismatch")
        part.replace(dst)

def archive_orbits(snap, out):
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for date, name in zip(DATES, ORBITS):
        matches = list(snap.rglob(name))
        require(matches, "Missing orbit " + name)
        require(len({digest(f) for f in matches}) == 1, "Conflicting orbit copies")
        src = matches[0]
        with zipfile.ZipFile(src) as z:
            require(z.testzip() is None, "Orbit CRC failed")
            members = [n for n in z.namelist() if n.endswith(".EOF")]
            require(len(members) == 1, "Unexpected EOF count")
            root = ET.fromstring(z.read(members[0]))
            start = root.find(".//{*}Validity_Start")
            stop = root.find(".//{*}Validity_Stop")
            require(start is not None and stop is not None, "Missing orbit validity")
            from datetime import datetime
            times = [datetime.fromisoformat(x.text.strip().removeprefix("UTC=")) for x in (start, stop)]
            acquisition = datetime.strptime(date + "055253", "%Y%m%d%H%M%S")
            require(times[0] <= acquisition <= times[1], "Orbit validity mismatch")
            osv = root.findall(".//{*}OSV")
            require(len(osv) > 0, "Empty state vector list")
        dst = out / name
        atomic_copy(src, dst)
        records.append(dict(date=date, name=name, sha256=digest(dst), size=dst.stat().st_size,
                            validity_start=start.text, validity_stop=stop.text, osv_count=len(osv)))
    return records

def plan_vh(base):
    catalog = base / "S1C_ORBIT37_DANA_TIMESERIES.json"
    require(digest(catalog) == CAT_HASH, "Catalog hash mismatch")
    products = json.loads(catalog.read_text())["value"]
    rows = []
    for date in DATES:
        candidates = [p for p in products if p.get("Online") and date+"T" in p["Name"] and "_COG" not in p["Name"]]
        require(len(candidates) == 1, "Ambiguous catalog selection " + date)
        p = candidates[0]
        archive = base / ("S1C_ORBIT37_" + date + "_VV.zip")
        require(digest(archive) == VV_HASHES[date], "Original VV archive hash mismatch")
        safe = base / "SAR_VV" / p["Name"]
        raw = (safe / "manifest.safe").read_bytes()
        with zipfile.ZipFile(archive) as z:
            require(z.read(p["Name"] + "/manifest.safe") == raw, "Manifest differs from archived original")
        objects = manifest_objects(raw)
        vh = [x for x in objects if x[0].startswith("measurement/") and "-vh-" in x[0]]
        require(len(vh) == 1, "Expected exactly one VH measurement")
        for rel, size, md5 in objects:
            if rel != vh[0][0]:
                require(verified(safe / rel, size, md5), "Existing SAFE member invalid: " + rel)
        rel, size, md5 = vh[0]
        rows.append(dict(date=date, id=p["Id"], name=p["Name"], path=rel, size=size, md5=md5,
                         already_verified=verified(safe / rel, size, md5)))
    return rows

def acquire_vh(base, rows):
    import requests
    missing = [r for r in rows if not r["already_verified"]]
    if not missing:
        return rows
    user = input("CDSE username: ")
    password = getpass.getpass("CDSE password: ")
    session = requests.Session()
    def auth():
        response = session.post("https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
            data={"grant_type":"password", "client_id":"cdse-public", "username":user, "password":password}, timeout=60)
        response.raise_for_status()
        session.headers["Authorization"] = "Bearer " + response.json()["access_token"]
    auth()
    for r in missing:
        dest = base / "SAR_VV" / r["name"] / r["path"]
        require(not dest.exists(), "Existing invalid VH; preserve and inspect: " + str(dest))
        part = dest.with_name(dest.name + ".part")
        require(not part.exists(), "Existing partial VH; inspect before retry: " + str(part))
        parts = [r["name"], *PurePosixPath(r["path"]).parts]
        url = ("https://download.dataspace.copernicus.eu/odata/v1/Products(" + r["id"] + ")" +
               "".join("/Nodes(" + quote(x, safe="") + ")" for x in parts) + "/$value")
        response = session.get(url, stream=True, timeout=(30,180))
        if response.status_code == 401:
            response.close()
            auth()
            response = session.get(url, stream=True, timeout=(30,180))
        with response:
            response.raise_for_status()
            with part.open("xb") as f:
                for chunk in response.iter_content(1024*1024):
                    f.write(chunk)
        require(verified(part, r["size"], r["md5"]), "VH byte verification failed; partial preserved")
        part.replace(dest)
        r["already_verified"] = True
        print("VH_VERIFIED", r["date"], flush=True)
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--snap", type=Path, default=Path.home()/".snap")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    require(not args.out.exists(), "Use a fresh output directory")
    rows = plan_vh(args.base)
    print(json.dumps(rows, indent=2))
    if not args.execute:
        print("PLAN_ONLY")
        return
    args.out.mkdir(parents=True)
    orbits = archive_orbits(args.snap, args.out/"POEORB")
    (args.out/"orbit_receipt.json").write_text(json.dumps(orbits, indent=2)+"\n")
    rows = acquire_vh(args.base, rows)
    for row in rows:
        path = args.base / "SAR_VV" / row["name"] / row["path"]
        require(verified(path, row["size"], row["md5"]), "Final VH readback failed")
        row["sha256"] = digest(path)
        row["manifest_data_objects_verified"] = 13
    report = dict(schema="sar-core-acquisition-v1", operational=False,
                  ledger_eligible=False, orbits=orbits, vh=rows,
                  complete_safe_certified=False)
    (args.out/"acquisition_receipt.json").write_text(json.dumps(report,indent=2)+"\n")
    files = sorted(p for p in args.out.rglob("*") if p.is_file())
    (args.out/"SHA256SUMS").write_text("".join(
        digest(p) + "  " + p.relative_to(args.out).as_posix() + "\n" for p in files))
    print("SAR_CORE_ACQUISITION_COMPLETE")

if __name__ == "__main__":
    main()
