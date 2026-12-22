"""Resume the Portinatx datum experiment on the explicitly VV-only original.

The failed run is immutable. No VH synthesis or dual-pol certification.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import xml.etree.ElementTree as ET
import zipfile
import zlib

import numpy as np
import rasterio
import tifffile

ARCHIVE = "a5ac43c4193e2340f3dbf298bb0e766eff14864c79d88e15b6c13c83ef281243"
DEM = {
    "B": "2ccfaa6a1426088bb5948fd7074fa8a87f343e593b6807cfa4170c6dba7ec8d8",
    "C": "9524294318f536f280691a5b46620d9e2ed57a7eba27ad600646c159d8543489",
}
ORIGINAL_GRAPH = {
    "RD": "0d8811bc65eb35b0659150aae37c6e20ab30ab54284ccf2b772df83e33749f86",
    "RTC": "e0217e0d120b8eb3104dc739a743b4e45b414de6e7d2a150fe84fa6831fe86ff",
}
AUX = {"elevation", "localIncidenceAngle", "layoverShadowMask"}
SCENARIOS = [(s,m) for s in ("A","B","C") for m in ("RD","RTC")]

def need(ok, msg):
    if not ok:
        raise ValueError(msg)

def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def validate_product(path, mode):
    with tifffile.TiffFile(path) as t:
        root = ET.fromstring(t.pages[0].tags[65000].value)
    records = [(int(x.findtext("BAND_INDEX")),x.findtext("BAND_NAME"))
               for x in root.findall(".//Spectral_Band_Info")]
    names = [name for _,name in sorted(records)]
    expected = AUX | {"Sigma0_VV" if mode=="RD" else "Gamma0_VV"}
    need(len(names)==4 and set(names)==expected and
         sorted(i for i,_ in records)==list(range(4)), "Unexpected named bands: "+str(names))
    with rasterio.open(path) as d:
        need(d.count==4 and d.crs and d.crs.to_epsg()==32631, "Unexpected CRS/count")
        need(d.shape==(565,529) and tuple(d.transform)[:6]==(10,0,369405,0,-10,4333405),
             "Unexpected grid; preserve product for alignment audit")
        need(all(x=="float32" for x in d.dtypes),"Unexpected band data type")
        a=d.read()
        b={name:a[i] for i,name in enumerate(names)}
        vv=b["Sigma0_VV" if mode=="RD" else "Gamma0_VV"]
        valid=np.isfinite(a).all(axis=0)&(vv>0)&(b["localIncidenceAngle"]>0)&(b["localIncidenceAngle"]<90)&(b["layoverShadowMask"]==0)
        need(valid.any(),"No valid VV support")
        return dict(bands=names,shape=list(d.shape),transform=list(d.transform),crs=d.crs.to_string(),
                    valid_cells=int(valid.sum()),sha256=sha(path))

def verify_extraction(archive, work):
    need(sha(archive)==ARCHIVE,"Wrong source archive")
    with zipfile.ZipFile(archive) as z:
        names=[]
        for i in z.infolist():
            p=PurePosixPath(i.filename)
            need(not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
                 and not stat.S_ISLNK(i.external_attr>>16),"Unsafe archive entry")
            if i.is_dir():
                continue
            names.append(i.filename)
            path=work/i.filename
            need(path.is_file() and not path.is_symlink() and path.stat().st_size==i.file_size,
                 "Extracted input missing or wrong size: "+i.filename)
            crc=0
            with path.open("rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""):
                    crc=zlib.crc32(chunk,crc)
            need(crc==i.CRC,"Extracted input CRC mismatch: "+i.filename)
        need(len(names)==len(set(names)),"Duplicate archive entries")
        manifests=[x for x in names if x.endswith(".SAFE/manifest.safe")]
        need(len(manifests)==1,"Expected one manifest")
        safe=(work/manifests[0]).parent
        measurements=[x for x in names if "/measurement/" in x and x.lower().endswith((".tif",".tiff"))]
        need(len(measurements)==1 and "-vv-" in measurements[0].lower(),"Not the expected VV-only subset")
        actual={x.relative_to(work).as_posix() for x in safe.rglob("*") if x.is_file()}
        need(actual==set(names),"Extracted SAFE inventory differs")
        return work/manifests[0]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("previous","work","archive","snap","out"):
        p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=False)
    receipt=dict(schema="sar-dem-snap-resume-vv-v1",polarization="VV",dual_pol_verified=False,
                 operational=False,ledger_eligible=False,datum_verified=False,snap_replay_verified=False,runs=[])
    try:
        # The previous manifest binds the completed baseline, six graphs and logs.
        entries={}
        for line in (a.previous/"SHA256SUMS").read_text().splitlines():
            h,n=line.split(maxsplit=1)
            need(Path(n).name==n and n not in entries,"Unsafe previous manifest")
            need(sha(a.previous/n)==h,"Previous result changed: "+n)
            entries[n]=h
        need(len(entries)==12,"Unexpected previous manifest inventory")
        receipt["previous_manifest_sha256"]=sha(a.previous/"SHA256SUMS")
        prev=json.loads((a.previous/"run_receipt.json").read_text())
        need(prev.get("error")=="ValueError: Unexpected SNAP product","Unexpected previous run")
        need(json.loads((a.previous/"coast_receipt.json").read_text())["gate_pass"] is True,"Coast gate absent")
        for s,h in DEM.items():
            f=a.work/("DEM_"+s+"_classic.tif")
            need(sha(f)==h and prev["classic"][s]["output_sha256"]==h,"Classic DEM changed")
        scene=verify_extraction(a.archive,a.work)
        for s,m in SCENARIOS:
            n=s+"_"+m+".xml"
            need(n in entries,"Missing graph")
            if s=="A":
                need(entries[n]==ORIGINAL_GRAPH[m],"Baseline graph mismatch")
            else:
                root=ET.parse(a.previous/n).getroot()
                terrain=[x for x in root.findall("node") if x.findtext("operator") in ("Terrain-Correction","Terrain-Flattening")]
                need(len(terrain)==(1 if m=="RD" else 2),"Unexpected terrain operator count")
                for node in terrain:
                    need(node.findtext("parameters/demName")=="External DEM" and
                         node.findtext("parameters/externalDEMFile")=="$"+"{dem}" and
                         node.findtext("parameters/externalDEMApplyEGM")=="false" and
                         node.findtext("parameters/externalDEMNoDataValue")=="-32768","External DEM gate mismatch")
            shutil.copyfile(a.previous/n,a.out/n)
        for n in ("coast_receipt.json","Terrain-Correction.txt","Terrain-Flattening.txt"):
            shutil.copyfile(a.previous/n,a.out/n)
        shutil.copyfile(a.previous/"A_RD.tif",a.out/"A_RD.tif")
        shutil.copyfile(a.previous/"A_RD.log",a.out/"A_RD.log")
        receipt["runs"].append(dict(scenario="A",mode="RD",status="REUSED_VERIFIED",
                                   **validate_product(a.out/"A_RD.tif","RD")))
        for s,m in SCENARIOS[1:]:
            name=s+"_"+m
            dest=a.out/(name+".tif")
            cmd=[str(a.snap),str(a.out/(name+".xml")),"-Pinput="+str(scene),
                 "-Poutput="+str(dest)]
            if s!="A":
                cmd.append("-Pdem="+str(a.work/("DEM_"+s+"_classic.tif")))
            cmd.extend(["-q","2","-c","1024M","-e"])
            row=dict(scenario=s,mode=m,status="STARTED")
            receipt["runs"].append(row)
            print(name,flush=True)
            with (a.out/(name+".log")).open("xb") as f:
                result=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT)
            row["returncode"]=result.returncode
            need(result.returncode==0,"SNAP failed: "+name)
            row.update(validate_product(dest,m),status="OUTPUT_VERIFIED_VV")
        receipt["all_six_outputs_readable"]=True
    except Exception as exc:
        receipt["error"]=type(exc).__name__+": "+str(exc)
        raise
    finally:
        (a.out/"resume_receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
        files=sorted(x for x in a.out.iterdir() if x.is_file())
        (a.out/"SHA256SUMS").write_text("".join(f"{sha(x)}  {x.name}\n" for x in files))
        print("Receipts:",a.out,flush=True)

if __name__=="__main__":
    main()
