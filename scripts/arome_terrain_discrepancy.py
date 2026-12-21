"""Diagnose archived terrain mismatch without provider access or thermal replay."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from statistics import median, mean
import tempfile
import zipfile

from alp_radiation_preserve import download_original
from arome_xema_m2s import constant_geometry, TERRAIN_TOLERANCE_M
from arome_xema_multicell import targets

PINS = {
    17424469474: (39165, "993f1e20eb866a12ea18ec3cacf52fa3db752b49b3c543a45642dec2f8a5f4a2"),
    17426507186: (1133105, "e0182afed0f39d81ecba50c176b14c5dec8868b49c0d2a929f0e66e0ae1567aa"),
}


def read_pin(aid,download):
    raw=download(aid)
    size,digest=PINS[aid]
    if len(raw)!=size or sha256(raw).hexdigest()!=digest:raise ValueError("pinned ZIP mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("CRC mismatch")
        if len(set(z.namelist()))!=len(z.namelist()):raise ValueError("duplicate member")
        return {name:z.read(name) for name in z.namelist()}


def stats(deltas):
    if not deltas:return {"n":0,"mean_m":None,"median_m":None,"mae_m":None,"rmse_m":None,"max_abs_m":None}
    return {"n":len(deltas),"mean_m":mean(deltas),"median_m":median(deltas),
            "mae_m":mean(abs(x) for x in deltas),"rmse_m":mean(x*x for x in deltas)**.5,
            "max_abs_m":max(abs(x) for x in deltas)}


def diagnose(model,official):
    if set(model)!=set(official) or set(model)!=set(targets()):raise ValueError("incomplete cells")
    rows=[]
    for key in sorted(model):
        a,b=model[key],official[key]
        if tuple(a["cell"])!=tuple(b["cell"]):raise ValueError("nonidentical native cell")
        rows.append({"station":key[0],"offset":list(key[1:]),"cell":list(a["cell"]),
                     "sp2_m":a["height_m"],"constant_m":b["height_m"],
                     "delta_m":a["height_m"]-b["height_m"]})
    offsets=[]
    # Same 3x3 central support for all nine alignment hypotheses. Descriptive only.
    central=[k for k in sorted(model) if abs(k[1])<=1 and abs(k[2])<=1]
    for i in (-1,0,1):
        for j in (-1,0,1):
            errors=[model[k]["height_m"]-official[k[0],k[1]+i,k[2]+j]["height_m"] for k in central]
            offsets.append({"shift_ij":[i,j],**stats(errors)})
    return {"rows":rows,"all":stats([x["delta_m"] for x in rows]),
            "within_1m":sum(abs(x["delta_m"])<=TERRAIN_TOLERANCE_M for x in rows),
            "stations":{sid:stats([x["delta_m"] for x in rows if x["station"]==sid])
                        for sid in sorted({k[0] for k in model})},
            "alignment_hypotheses":offsets,"common_alignment_n":len(central),
            "note":"Shift diagnostics only; never shift or correct model terrain retrospectively."}


def replay(out,download=download_original):
    multi=read_pin(17424469474,download)
    mismatch=read_pin(17426507186,download)
    a=json.loads(multi["receipt.json"]);b=json.loads(mismatch["receipt.json"])
    if a["schema"]!="arome-xema-multicell/1" or b["schema"]!="arome-xema-m2s/1":raise ValueError("schema")
    model={}
    for s in a["stations"]:
        for c in s["candidates"]:
            k=(s["station"],*c["offset"])
            if k in model:raise ValueError("duplicate")
            model[k]={"cell":c["cell"],"height_m":c["terrain_m"]}
    raw=mismatch["constant.grib2"]
    if sha256(raw).hexdigest()!=b["constant"]["sha256"]:raise ValueError("constant hash mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"constant.grib2";path.write_bytes(raw)
        official,inventory=constant_geometry(path,targets())
    result=diagnose(model,official)
    if result["within_1m"]!=b["geometry"]["matches"] or abs(result["all"]["max_abs_m"]-b["geometry"]["max_abs_delta_m"])>1e-6:
        raise ValueError("archived mismatch not reproduced")
    report={"schema":"arome-terrain-discrepancy/1","source_artifacts":{str(k):v for k,v in PINS.items()},
            "constant":b["constant"],"constant_inventory":inventory,"cycle":a["cycle"],
            "diagnostic":result,"verified_model_elevation":False,"calibrated":False,"ledger_eligible":False}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(raw,encoding="utf-8")
    print(json.dumps({"all":result["all"],"stations":result["stations"],"within_1m":result["within_1m"],
                      "alignment_hypotheses":result["alignment_hypotheses"],"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    replay(p.parse_args().out)
