"""Frozen ZD threshold and altitude-coordinate sensitivity, research only."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import zipfile

from arome_m2h import STATIONS, read_hp2
from arome_m2h_hp2_brackets import (
    THERMAL_ARTIFACT, thermal_records, HP2_SOURCE_SHA, HP2_SOURCE_BYTES,
    decode, interpolate_witness,
)
from arome_hp2_vertical_witness import R, read_sp2, fetch_hp2
from alp_radiation_preserve import download_original

WITNESS_ARTIFACT=17439059538
WITNESS_SHA="6e024ae2c35296ae70e1a7f7a208fbe0ff719b8c1da7a1d751fc60c9515fe33e"
WITNESS_RECEIPT_SHA="113f98134a610f3f38a223bcfc84aec933f8b34e729cd4e7c600a68b190ad21c"
CAPS=(300,350,400)
OFFSETS=(0.,0.5,1.,2.)
LEVELS=(250,375)

def rank(candidates,cap):
    eligible=[c for c in candidates if 8<=c["delta_m"]<=cap and c["distance_m"]<=7000]
    return len(eligible), min(eligible,key=lambda c:(c["delta_m"],c["distance_m"],c["key"])) if eligible else None

def robust(target,a,b,offset):
    return a<=target-offset and target+offset<=b

def spherical(h):
    return R*h/(R-h)

def frozen_witness(download=download_original):
    raw=download(WITNESS_ARTIFACT)
    if len(raw)!=21044679 or sha256(raw).hexdigest()!=WITNESS_SHA:raise ValueError("witness ZIP identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("witness CRC")
        receipt=z.read("receipt.json")
        if sha256(receipt).hexdigest()!=WITNESS_RECEIPT_SHA:raise ValueError("witness receipt")
        d=json.loads(receipt)
        if d["schema"]!="arome-m2h-exact-hp2-witness/1" or len(d["records"])!=28 or len(d["fields"])!=35 or len(d["zd_candidates"])!=25:
            raise ValueError("witness roster")
        for f in d["fields"]:
            b=z.read(f["filename"])
            if len(b)!=f["bytes"] or sha256(b).hexdigest()!=f["sha256"]:raise ValueError("witness field")
    return d

def temperature_samples(raw,points,keys,tmp):
    import eccodes as e
    thermal_records(lambda _:raw)
    result={}
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        receipt=json.loads(z.read("receipt.json"))
        for f in receipt["packages"]["HP1"]["fields"]:
            if f["height_m"] not in LEVELS:continue
            p=tmp/"field.grib2";p.write_bytes(z.read(f["filename"]))
            with p.open("rb") as stream:
                gid=e.codes_grib_new_from_file(stream)
                if gid is None:raise ValueError("missing GRIB message")
                try:
                    for k in keys:
                        ref=points[k]
                        pt=e.codes_grib_find_nearest(gid,*ref["cell"])[0]
                        cell=(round(float(pt["lat"]),6),round((float(pt["lon"])+180)%360-180,6))
                        if tuple(ref["cell"])!=cell:raise ValueError("thermal cell mismatch")
                        v=float(pt["value"])
                        if not 180<v<330:raise ValueError("thermal QC")
                        result[k,f["height_m"],f["lead"]]=v
                finally:e.codes_release(gid)
            p.unlink()
    return result

def replay(out):
    w=frozen_witness();sp2,points=read_sp2();refs=read_hp2(points,sp2)
    decisions=[]
    for cap in CAPS:
        count,best=rank(w["zd_candidates"],cap)
        decisions.append({"cap_m":cap,"eligible":count,"selected":best})
    keys={tuple(d["selected"]["key"]) for d in decisions if d["selected"]}
    for k in keys:
        agl=STATIONS["ZD"]["elevation_m"]+2-refs[k][20]
        if not LEVELS[0]<=agl<=LEVELS[1]:raise ValueError("unexpected fixed ZD bracket")
    out.mkdir(parents=True,exist_ok=False)
    needed={(h,l):keys for h in LEVELS for l in range(7)} if keys else {}
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t);temps=temperature_samples(download_original(THERMAL_ARTIFACT),points,keys,tmp)
        path=tmp/"HP2.grib2";source=fetch_hp2(path)
        if source["sha256"]!=HP2_SOURCE_SHA or source["bytes"]!=HP2_SOURCE_BYTES:raise ValueError("HP2 source changed")
        fields,z=decode(path,sp2,points,needed,out)
    target=STATIONS["ZD"]["elevation_m"]+2
    records=[]
    for d in decisions:
        for l in range(7):
            if d["selected"] is None:
                records.append({"cap_m":d["cap_m"],"lead":l,"state":"UNKNOWN","reason":"NO_REFERENCE"});continue
            k=tuple(d["selected"]["key"]);a,b=LEVELS
            za,zb=z.get((k,a,l)),z.get((k,b,l));ta,tb=temps.get((k,a,l)),temps.get((k,b,l))
            gp=interpolate_witness(target,za,zb,ta,tb)
            geo=interpolate_witness(target,spherical(za),spherical(zb),ta,tb) if za is not None and zb is not None else {"state":"UNKNOWN","temperature_c":None}
            records.append({"cap_m":d["cap_m"],"lead":l,"state":gp["state"],"gp":gp,"spherical":geo,
                            "z_m":[za,zb],"t_k":[ta,tb],"key":list(k)})
    sensitivity=[]
    for r in w["records"]:
        if "geopotential_m" not in r:continue
        a,b=r["geopotential_m"];t=r["target_m"]
        sensitivity.append({"station":r["station"],"lead":r["lead"],"cases":[
            {"offset_m":u,"gp":robust(t,a,b,u),"spherical":robust(t,spherical(a),spherical(b),u)} for u in OFFSETS]})
    report={"schema":"arome-zd-threshold-sensitivity/1","decisions":decisions,"records":records,"altitude_sensitivity":sensitivity,
            "source":source,"fields":list(fields.values()),"expected_fields":len(needed),
            "operational_cap_m":300,"operational_zd":"UNKNOWN","calibrated":False,"ledger_eligible":False,
            "official_vertical_datum_verified":False,"note":"Sensitivity on known retrospective episode, not threshold tuning or prospective evidence; 350/400 m use same cell and are not independent forecasts. Offsets hypothetical, not measured uncertainties."}
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n";(out/"receipt.json").write_text(raw)
    print(json.dumps({"decoded":len(fields),"expected":len(needed),"counts":{str(c):sum(r["cap_m"]==c and r["state"]=="EXPERIMENTAL_WITNESSED" for r in records) for c in CAPS},"receipt_sha256":sha256(raw.encode()).hexdigest()}))
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);replay(p.parse_args().out)
