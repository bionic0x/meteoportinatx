"""Same-cycle 24/48h three-model contrast, preserving strict AROME support."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import time
from urllib.error import HTTPError
import zipfile

import arome_native_model_contrast as c
from arome_native_snow_series import CYCLE, INIT, POINTS
from geo05_grandvalira_ifs_fields import read_index,read_field

PINS={"arome":(12392,"02776207bdc3a1cca72a58f3cbb33c82f38d8844cebad6899d6e5fcfa4e92799"),
      "geometry":(1676067,"3a5bd203ae6ee671bfcb61e5f90888b0773718f9bbb3af779b45989555325571")}
LEADS=(24,48)


def archive(path,key):
    size,sha=PINS[key]
    if path.stat().st_size!=size or c.digest(path.read_bytes())!=sha:
        raise ValueError("archive identity")
    z=zipfile.ZipFile(path)
    if z.testzip() is not None:
        z.close();raise ValueError("archive CRC")
    return z


def triple(arome,lead,ifs,icon):
    a=c.compare_window(arome,"IFS",lead,ifs)
    b=c.compare_window(arome,"ICON-EU",lead,icon)
    ia={r["point"]:r for r in a["pairs"]}
    ib={r["point"]:r for r in b["pairs"]}
    rows=[]
    for p in POINTS:
        if p not in ia or p not in ib:continue
        x,y=ia[p],ib[p]
        if x["arome_kg_m2"]!=y["arome_kg_m2"] or x["arome_cell"]!=y["arome_cell"]:
            raise ValueError("different AROME support")
        rows.append({"point":p,"start_utc":x["start_utc"],"end_utc":x["end_utc"],
                     "arome_kg_m2":x["arome_kg_m2"],"ifs_kg_m2":x["other_kg_m2"],"icon_kg_m2":y["other_kg_m2"],
                     "arome_cell":x["arome_cell"],"ifs_cell":x["other_cell"],"icon_cell":y["other_cell"],
                     "ifs_sha256":x["source_sha256"],"icon_sha256":y["source_sha256"]})
    return {"lead":lead,"common_points":len(rows),"expected_points":len(POINTS),"pairs":rows,
            "arome_valid_hours":{p:sum(r["state"]=="VERIFIED" for r in arome[p]["intervals"][:lead]) for p in POINTS},
            "state":"COMPLETE" if len(rows)==len(POINTS) else "DEGRADED" if rows else "UNKNOWN",
            "skill_verified":False}


def run(arome_zip,geometry_zip,out):
    import eccodes as e
    out.mkdir(parents=True,exist_ok=False)
    with archive(arome_zip,"arome") as z:
        doc=json.loads(z.read("arome-packing-shadow.json"))
        if doc["cycle"]!=CYCLE or doc["originals_verified"]!=51 or doc["replay_equal"] is not True:
            raise ValueError("source replay not verified")
        ar=doc["mass"]
    with archive(geometry_zip,"geometry") as z:
        original=z.read("ICON-EU-1-SNOW_GSP.grib2")
        if c.digest(original)!=c.ICON_FIRST_SHA:raise ValueError("grid source mismatch")
        grid=c.icon_grid_key(original)
        indices=c.nearest_indices(c.decode_coords(z.read("CLAT.grib2"),"CLAT",grid),
                                  c.decode_coords(z.read("CLON.grib2"),"CLON",grid))
    report={"schema":"arome-native-24-48-contrast/1","cycle":CYCLE,"operational":False,
            "retrospective_acquisition":True,"captures":[],"comparisons":[],"observational_skill":False,
            "arome_archive_sha256":PINS["arome"][1],"geometry_sha256":PINS["geometry"][1]}
    stop=False
    for lead in LEADS:
        ifs={};icon={}
        for model,field in (("IFS","sf"),("ICON-EU","SNOW_GSP"),("ICON-EU","SNOW_CON")):
            row={"model":model,"field":field,"lead":lead,"state":"UNKNOWN"}
            report["captures"].append(row)
            if stop:
                row["reason"]="NOT_REQUESTED_AFTER_ACCESS_LIMIT";continue
            try:
                time.sleep(2)
                if model=="IFS":
                    base=c.IFS_ROOT+f"20261220060000-{lead}h-oper-fc"
                    idx=read_index(base+".index")
                    (out/f"ifs-{lead}.index").write_bytes(idx)
                    entry=c.select_ifs(idx,lead)
                    row["index_sha256"]=c.digest(idx)
                    row["index_record"]=entry
                    time.sleep(2)
                    data,header=read_field(base+".grib2",entry["_offset"],entry["_length"])
                    row["content_range"]=header;row["url"]=base+".grib2"
                else:
                    source=c.ICON_ROOT+f"{field}/r/2026-12-20T06%3A00/s/PT{lead:03d}H00M.grib2"
                    row["url"]=source;data=c.get(source)
                name=f"{model}-{lead}-{field}.grib2"
                (out/name).write_bytes(data)
                row.update(file=name,bytes=len(data),sha256=c.digest(data))
                decoded=c.decode_field(data,model,field,lead,grid,indices)
                (ifs if model=="IFS" else icon)[field]=decoded
                row.update(state="VERIFIED",decoded=decoded)
            except (OSError,ValueError,TypeError,KeyError,RuntimeError,e.CodesInternalError) as exc:
                row["error_type"]=type(exc).__name__
                if isinstance(exc,HTTPError):
                    row["http_status"]=exc.code
                    if exc.code in (401,403,429):stop=True
        report["comparisons"].append(triple(ar,lead,ifs,icon))
    now=datetime.now(timezone.utc)
    report["acquired_at"]=now.isoformat()
    report["observations"]=[{"lead":lead,"valid_to":(INIT+timedelta(hours=lead)).isoformat(),
                            "eligible_after":(INIT+timedelta(hours=lead+48)).isoformat(),
                            "state":"NOT_MATURE" if now<INIT+timedelta(hours=lead+48) else "UNKNOWN_NO_ADMITTED_OBSERVATIONS",
                            "score":None} for lead in LEADS]
    (out/"receipt.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"captures":[{k:v for k,v in x.items() if k not in ("decoded","index_record")} for x in report["captures"]],
                      "comparisons":report["comparisons"],"observations":report["observations"]},allow_nan=False))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("arome","geometry","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    run(a.arome,a.geometry,a.out)
