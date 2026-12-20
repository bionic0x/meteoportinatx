"""One bounded missing-component acquisition, after independent frozen-grid replay."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from urllib.error import HTTPError
import zipfile

import eccodes as e
import arome_native_model_contrast as c

ARCHIVE_SHA="3a5bd203ae6ee671bfcb61e5f90888b0773718f9bbb3af779b45989555325571"
PLAN=((1,"SNOW_CON"),(3,"SNOW_GSP"),(3,"SNOW_CON"))

def run(archive,geometry,first,out):
    if archive.stat().st_size!=1676067 or c.digest(archive.read_bytes())!=ARCHIVE_SHA:
        raise ValueError("frozen archive mismatch")
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise ValueError("frozen archive CRC")
        snow=z.read("ICON-EU-1-SNOW_GSP.grib2")
        if c.digest(snow)!=c.ICON_FIRST_SHA:
            raise ValueError("original snow component mismatch")
        grid=c.icon_grid_key(snow)
        indices=c.nearest_indices(c.decode_coords(z.read("CLAT.grib2"),"CLAT",grid),
                                  c.decode_coords(z.read("CLON.grib2"),"CLON",grid))
    witness=json.loads(geometry.read_text())
    if (witness["original_zip_sha256"]!=ARCHIVE_SHA or witness["grid_uuid"]!=c.ICON_UUID
            or witness["indices_zero_based"]!=indices):
        raise ValueError("independent geometry mismatch")
    raw=first.read_bytes()
    if c.digest(raw)!=c.FIRST_SHA:
        raise ValueError("original AROME mismatch")
    arome=c.reconstruct([{"lead":1,"state":"VERIFIED",**c.decode(raw,1)}])
    fields={1:{"SNOW_GSP":c.decode_field(snow,"ICON-EU","SNOW_GSP",1,grid,indices)},3:{}}
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    stopped=False
    for lead,field in PLAN:
        row={"lead":lead,"field":field,"state":"UNKNOWN","url":c.icon_url(field,lead)}
        rows.append(row)
        if stopped:
            row["reason"]="NOT_REQUESTED_AFTER_ACCESS_LIMIT"
            continue
        row["requested_at_utc"]=datetime.now(timezone.utc).isoformat()
        try:
            time.sleep(2)
            data=c.get(row["url"])
            name=f"ICON-EU-{lead}-{field}.grib2"
            (out/name).write_bytes(data)
            row.update(file=name,bytes=len(data),sha256=c.digest(data))
            fields[lead][field]=c.decode_field(data,"ICON-EU",field,lead,grid,indices)
            row.update(state="VERIFIED",decoded=fields[lead][field])
        except (OSError,ValueError,RuntimeError,KeyError,TypeError,e.CodesInternalError) as exc:
            row["error_type"]=type(exc).__name__
            if isinstance(exc,HTTPError):
                row["http_status"]=exc.code
                if exc.code in (401,403,429):
                    stopped=True
        finally:
            row["finished_at_utc"]=datetime.now(timezone.utc).isoformat()
    report={"schema":"icon-native-missing-components/1","cycle":c.CYCLE,
            "original_archive_sha256":ARCHIVE_SHA,"geometry_sha256":c.digest(geometry.read_bytes()),
            "arome_first_sha256":c.FIRST_SHA,"captures":rows,
            "comparisons":[c.compare_window(arome,"ICON-EU",lead,fields[lead]) for lead in (1,3)],
            "skill_verified":False,"operational":False,"retrospective":True,
            "note":"Three-hour fields preserved for separate 51-hour AROME archive replay. No repeated original requests."}
    report["sha256_receipt"]=c.digest(json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print("Verified missing components:",sum(r["state"]=="VERIFIED" for r in rows),"/",len(PLAN))
    return 0 if all(r["state"]=="VERIFIED" for r in rows) else 2

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("archive","geometry","first","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    raise SystemExit(run(a.archive,a.geometry,a.first,a.out))
