"""Diagnose original M2-H metadata rejection without changing its acceptance gate."""
import argparse
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from arome_m2h import fetch, read_sp2, CYCLE


def differences(actual,expected):
    return {k:{"actual":actual.get(k),"expected":v} for k,v in expected.items() if actual.get(k)!=v}


def probe(out):
    import eccodes as e
    sp2,_=read_sp2()
    fields=[]
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"SP1.grib2"
        source=fetch("SP1",path)
        with path.open("rb") as stream:
            while True:
                offset=stream.tell()
                gid=e.codes_grib_new_from_file(stream)
                if gid is None:break
                try:
                    key=tuple(e.codes_get(gid,k) for k in ("discipline","parameterCategory","parameterNumber","typeOfLevel"))
                    if key not in ((0,0,0,"heightAboveGround"),(0,3,4,"heightAboveGround")):continue
                    h=e.codes_get(gid,"level")
                    lead=e.codes_get(gid,"endStep")
                    if h!=2 or not 0<=lead<=6:continue
                    keys=("centre","dataDate","dataTime","validityDate","validityTime","stepType","stepUnits",
                          "gridType","generatingProcessIdentifier","units","typeOfFirstFixedSurface","md5GridSection")
                    actual={k:e.codes_get(gid,k) for k in keys}
                    when=datetime.fromisoformat(CYCLE.replace("Z","+00:00"))+timedelta(hours=lead)
                    expected={"centre":"lfpw","dataDate":20261220,"dataTime":1200,
                              "validityDate":int(when.strftime("%Y%m%d")),"validityTime":int(when.strftime("%H%M")),
                              "stepType":"instant","stepUnits":1,"gridType":"regular_ll",
                              "generatingProcessIdentifier":sp2["metadata"]["generatingProcessIdentifier"],
                              "md5GridSection":sp2["grid_sha"],"typeOfFirstFixedSurface":103}
                    if key[:3]==(0,0,0):expected["units"]="K"
                    raw=e.codes_get_message(gid)
                    name=f"SP1-{key[1]}-{key[2]}-{lead}h-{offset}.grib2"
                    (out/name).write_bytes(raw)
                    fields.append({"parameter":list(key),"lead":lead,"offset":offset,"bytes":len(raw),
                                   "sha256":sha256(raw).hexdigest(),"filename":name,"actual":actual,
                                   "mismatches":differences(actual,expected)})
                finally:e.codes_release(gid)
    result={"schema":"arome-sp1-metadata-diagnostic/1","cycle":CYCLE,"source":source,
            "original_failed_run":50780559155,"fields":fields,"count":len(fields),
            "mismatch_count":sum(bool(x["mismatches"]) for x in fields),
            "m2h_enabled":False,"calibrated":False,"note":"Diagnostic only; does not accept mismatched source fields or compute temperature. If no SP1 mismatch, inspect HP1 separately."}
    raw=json.dumps(result,sort_keys=True,allow_nan=False,indent=2)+"\n"
    (out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({"count":len(fields),"mismatch_count":result["mismatch_count"],
                      "differences":[{"parameter":x["parameter"],"lead":x["lead"],"mismatches":x["mismatches"]} for x in fields],
                      "receipt_sha256":sha256(raw.encode()).hexdigest()}))
    if not fields:raise ValueError("no selected SP1 fields")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    probe(p.parse_args().out)
