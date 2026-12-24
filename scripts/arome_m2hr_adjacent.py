"""M2-HR: robust piecewise native profiles, frozen retrospective experiment only."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import zipfile

from arome_m2h import LEVELS, MAX_GAP
from arome_m2h_hp2_brackets import thermal_records, HP2_SOURCE_SHA, HP2_SOURCE_BYTES, decode
from arome_hp2_vertical_witness import R, read_sp2, fetch_hp2
from arome_xema_native_m2 import valid
from alp_radiation_preserve import download_original

WITNESS_ARTIFACT=17439059538
WITNESS_SHA="6e024ae2c35296ae70e1a7f7a208fbe0ff719b8c1da7a1d751fc60c9515fe33e"
WITNESS_RECEIPT_SHA="113f98134a610f3f38a223bcfc84aec933f8b34e729cd4e7c600a68b190ad21c"
OFFSETS=(0.,0.5,1.,2.)
ROSTER={"DP":(10,20),"Z3":(20,35,50),"Z9":(200,250)}

def envelope(levels, heights, temps, target, offset):
    """Piecewise linear envelope over all touched segments, including internal knots."""
    unknown={"state":"UNKNOWN","temperature_c":None,"range_c":None}
    if not valid(offset) or offset<0 or not valid(target):return {**unknown,"reason":"INVALID_TARGET"}
    if len(levels)<2 or len(heights)!=len(levels) or len(temps)!=len(levels):
        return {**unknown,"reason":"MISSING_LEVEL"}
    if any(h not in LEVELS for h in levels) or any(LEVELS.index(b)!=LEVELS.index(a)+1 for a,b in zip(levels,levels[1:])):
        return {**unknown,"reason":"NONADJACENT_LEVELS"}
    if not all(valid(z) and -500<z<12000 for z in heights) or not all(valid(t) and 180<t<330 for t in temps):
        return {**unknown,"reason":"MISSING_OR_INVALID_LEVEL"}
    if any(not 0<b-a<=MAX_GAP for a,b in zip(heights,heights[1:])):
        return {**unknown,"reason":"INVALID_VERTICAL_ORDER_OR_GAP"}
    low,high=target-offset,target+offset
    if low<heights[0] or high>heights[-1]:return {**unknown,"reason":"OUTSIDE_PROFILE"}
    def at(z):
        for a,b,ta,tb in zip(heights,heights[1:],temps,temps[1:]):
            if a<=z<=b:return ta+(tb-ta)*(z-a)/(b-a)-273.15
        raise AssertionError("unbracketed target")
    knots=[low,high]+[z for z in heights if low<z<high]
    values=[at(z) for z in knots]
    used=[[a,b] for a,b,za,zb in zip(levels,levels[1:],heights,heights[1:]) if max(low,za)<=min(high,zb)]
    return {"state":"EXPERIMENTAL_ROBUST","temperature_c":at(target),"range_c":[min(values),max(values)],"segments_m":used}

def combined(levels,z,t,target,offset):
    gp=envelope(levels,z,t,target,offset)
    geo=envelope(levels,[R*h/(R-h) if valid(h) and -500<h<12000 else None for h in z],t,target,offset)
    ok=all(x["state"]=="EXPERIMENTAL_ROBUST" for x in (gp,geo))
    return {"offset_m":offset,"gp":gp,"spherical":geo,
            "state":"EXPERIMENTAL_ROBUST" if ok else "UNKNOWN",
            "envelope_c":[min(gp["range_c"][0],geo["range_c"][0]),max(gp["range_c"][1],geo["range_c"][1])] if ok else None}

def original_witness():
    raw=download_original(WITNESS_ARTIFACT)
    if len(raw)!=21044679 or sha256(raw).hexdigest()!=WITNESS_SHA:raise ValueError("witness ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("witness CRC")
        receipt=z.read("receipt.json")
        if sha256(receipt).hexdigest()!=WITNESS_RECEIPT_SHA:raise ValueError("witness receipt")
        d=json.loads(receipt)
        if d["schema"]!="arome-m2h-exact-hp2-witness/1" or len(d["records"])!=28 or len(d["fields"])!=35:
            raise ValueError("witness roster")
        for f in d["fields"]:
            b=z.read(f["filename"])
            if len(b)!=f["bytes"] or sha256(b).hexdigest()!=f["sha256"]:raise ValueError("witness message")
    return d

def replay(out):
    w=original_witness()
    frozen={(r["station"],r["lead"]):r for r in thermal_records()}
    sp2,points=read_sp2()
    needed={}
    for r in w["records"]:
        if r["station"]!="Z3":continue
        f=frozen[r["station"],r["lead"]]
        if f["m2h"]["levels_m"]!=[20,35]:raise ValueError("unexpected frozen bracket")
        k=tuple(f["selected"])
        if tuple(f["cell"])!=tuple(points[k]["cell"]):raise ValueError("cell mismatch")
        needed[50,r["lead"]]={k}
    if len(needed)!=7:raise ValueError("unexpected 50m roster")
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"HP2.grib2";source=fetch_hp2(path)
        if source["sha256"]!=HP2_SOURCE_SHA or source["bytes"]!=HP2_SOURCE_BYTES:raise ValueError("HP2 source changed")
        fields,samples=decode(path,sp2,points,needed,out)
    result=[]
    for r in w["records"]:
        sid,lead=r["station"],r["lead"]
        row={"station":sid,"lead":lead}
        if sid not in ROSTER:
            result.append({**row,"state":"UNKNOWN","reason":"NO_REFERENCE","cases":[]});continue
        f=frozen[sid,lead];k=tuple(f["selected"])
        if r["levels_m"]!=f["m2h"]["levels_m"] or tuple(f["cell"])!=tuple(points[k]["cell"]):
            raise ValueError("frozen profile mismatch")
        z_by_level=dict(zip(r["levels_m"],r["geopotential_m"]))
        if sid=="Z3":z_by_level[50]=samples.get((k,50,lead))
        levels=ROSTER[sid];z=[z_by_level.get(h) for h in levels];t=[f["profile_k"].get(str(h)) for h in levels]
        cases=[combined(levels,z,t,r["target_m"],u) for u in OFFSETS]
        result.append({**row,"levels_m":levels,"geopotential_m":z,"profile_k":t,"target_m":r["target_m"],
                       "cases":cases,"state":cases[1]["state"]})
    counts={str(u):sum(any(c["offset_m"]==u and c["state"]=="EXPERIMENTAL_ROBUST" for c in r["cases"]) for r in result) for u in OFFSETS}
    report={"schema":"arome-m2hr-adjacent/1","source":source,"parent_witness_artifact":WITNESS_ARTIFACT,
            "parent_receipt_sha256":WITNESS_RECEIPT_SHA,"fields":list(fields.values()),"expected_fields":7,
            "records":result,"robust_counts":counts,"operational_cap_m":300,"calibrated":False,
            "ledger_eligible":False,"official_vertical_datum_verified":False,
            "note":"Hypothetical altitude sensitivity, not probabilistic uncertainty; fixed cells and prescribed adjacent levels. No Z2 imputation, no extrapolation, no skill or operational promotion."}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n";(out/"receipt.json").write_text(raw,encoding="utf-8")
    print(json.dumps({"decoded":len(fields),"robust_counts":counts,"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
