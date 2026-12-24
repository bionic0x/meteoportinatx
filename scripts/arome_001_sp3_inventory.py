"""Diagnostic only: preserve SP3 native records including GRIB edition and missing keys."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from arome_grid_orography_001 import fetch, URL

KEYS=("edition","centre","discipline","parameterCategory","parameterNumber","typeOfLevel","level",
      "shortName","name","units","dataDate","dataTime","validityDate","validityTime","endStep",
      "stepType","gridType","iDirectionIncrementInDegrees","jDirectionIncrementInDegrees",
      "generatingProcessIdentifier","typeOfFirstFixedSurface","md5GridSection","paramId",
      "indicatorOfParameter","table2Version","indicatorOfTypeOfLevel")

def replay(out):
    import eccodes as e
    out.mkdir(parents=True,exist_ok=False)
    fields=[]
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"SP3.grib";source=fetch(p)
        with p.open("rb") as f:
            while True:
                offset=f.tell();g=e.codes_grib_new_from_file(f)
                if g is None:break
                try:
                    if len(fields)>=32:raise ValueError("fixed message limit")
                    raw=e.codes_get_message(g);name=f"SP3-native-{len(fields):02d}.grib"
                    (out/name).write_bytes(raw)
                    m={};missing=[]
                    for k in KEYS:
                        if not e.codes_is_defined(g,k):missing.append(k);continue
                        try:m[k]=e.codes_get(g,k)
                        except e.CodesInternalError:missing.append(k)
                    fields.append({"filename":name,"offset":offset,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                                   "metadata":m,"missing_keys":missing})
                finally:e.codes_release(g)
    d={"schema":"arome-001-sp3-native-inventory/1","url":URL,"source":source,"fields":fields,
       "original_failed_run":50814275827,"comparison_executed":False,"calibrated":False}
    raw=json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+"\n";(out/"receipt.json").write_text(raw)
    print(json.dumps({"fields":fields,"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return d

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
