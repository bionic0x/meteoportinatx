"""Controlled Mac SNAP replay. Original inputs remain immutable."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import zipfile

import numpy as np
import rasterio
import sar_dem_snap_abc as abc

ARCHIVE_SHA="a5ac43c4193e2340f3dbf298bb0e766eff14864c79d88e15b6c13c83ef281243"
WHEEL_SHA="d38c431e9ab348bfda72bc8cfef6b45814c1e5cec69f4aff0754ebb10fedcf43"


def classic(source, dest, expected):
    abc.require(abc.sha(source)==expected,"Original DEM hash mismatch")
    partial = dest.with_suffix(".partial.tif")
    abc.require(not dest.exists() and not partial.exists(),"Destination already exists")
    # Classic TIFF, uncompressed strips: avoid BigTIFF and floating-point
    # compression predictor support assumptions in the installed Java reader.
    from rasterio.windows import Window
    with rasterio.open(source) as a:
        p=a.profile.copy()
        p.update(BIGTIFF="NO",compress="none",tiled=False,blockysize=64)
        p.pop("blockxsize",None)
        with rasterio.open(partial,"w",**p) as b:
            b.update_tags(**a.tags())
            for y in range(0,a.height,256):
                w=Window(0,y,a.width,min(256,a.height-y))
                b.write(a.read(1,window=w),1,window=w)
        with rasterio.open(partial) as b:
            abc.require(a.shape==b.shape and a.crs==b.crs and a.transform==b.transform
                        and a.nodata==b.nodata and a.tags()==b.tags(),"Classic TIFF metadata mismatch")
            n=0
            for y in range(0,a.height,256):
                w=Window(0,y,a.width,min(256,a.height-y))
                x,yv=a.read(1,window=w),b.read(1,window=w)
                abc.require(x.dtype==yv.dtype==np.dtype("float32")
                            and np.isfinite(yv).all() and np.array_equal(x.view("uint32"),yv.view("uint32")),
                            "Classic TIFF pixel mismatch")
                n+=x.size
    with partial.open("rb") as f:
        abc.require(f.read(4) in (b"II*"+bytes([0]),b"MM"+bytes([0])+b"*"),"Not classic TIFF")
    partial.rename(dest)
    return dict(source_sha256=expected,output_sha256=abc.sha(dest),bytes=dest.stat().st_size,
                exact_float32_cells=n,classic_tiff=True,compression="none")

def safe_unpack(archive, directory):
    with zipfile.ZipFile(archive) as z:
        names=[]
        for i in z.infolist():
            p=PurePosixPath(i.filename)
            abc.require(not p.is_absolute() and ".." not in p.parts
                        and "\\" not in i.filename and not stat.S_ISLNK(i.external_attr>>16),
                        "Unsafe ZIP path")
            names.append(i.filename)
        abc.require(len(names)==len(set(names)),"Duplicate ZIP entries")
        manifests=[x for x in names if x.endswith(".SAFE/manifest.safe")]
        abc.require(len(manifests)==1,"Expected one SAFE")
        z.extractall(directory)
        return directory/manifests[0]


def capture(cmd, log, check=True):
    with log.open("xb") as f:
        result=subprocess.run([str(x) for x in cmd],stdout=f,stderr=subprocess.STDOUT)
    if check:
        abc.require(result.returncode==0,"SNAP failed: "+str(log))
    return result.returncode


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("mosaics","out"):
        p.add_argument("--"+name,required=True,type=Path)
    for name in ("templates","archive","snap","wheel"):
        p.add_argument("--"+name,type=Path)
    p.add_argument("--prepare-only",action="store_true")
    a=p.parse_args()
    a.out=a.out.resolve()
    a.mosaics=a.mosaics.resolve()
    a.out.mkdir(parents=True,exist_ok=False)
    work=a.out/"WORK"
    results=a.out/"RESULTS"
    work.mkdir()
    results.mkdir()
    receipt=dict(schema="sar-dem-snap-run-v1",classic={},runs=[],operational=False,
                 ledger_eligible=False,datum_verified=False,snap_replay_verified=False)
    try:
        abc.require(abc.sha(a.mosaics/"mosaic_receipt.json")==abc.RECEIPT_SHA,"Original receipt mismatch")
        abc.require(abc.sha(a.mosaics/"PORTINATX_DEM_provenance.tif")==abc.PROVENANCE_SHA,"Provenance mismatch")
        for k,h in abc.DEM.items():
            src=a.mosaics/f"PORTINATX_DEM_{k}.tif"
            receipt["classic"][k]=classic(src,work/f"DEM_{k}_classic.tif",h)
        if a.prepare_only:
            return
        abc.require(all((a.templates,a.archive,a.snap)),"Templates, scene and SNAP are required")
        abc.require(a.snap.is_file(),"SNAP GPT not found")
        abc.require(abc.sha(a.archive)==ARCHIVE_SHA,"Scene ZIP hash mismatch")
        wheel=a.wheel
        if wheel is None:
            subprocess.run([sys.executable,"-m","pip","download","--only-binary=:all:","--no-deps",
                            "basemap-data-hires==2.0.0","-d",str(work)],check=True)
            wheel=work/"basemap_data_hires-2.0.0-py3-none-any.whl"
        abc.require(abc.sha(wheel)==WHEEL_SHA,"Coast wheel differs from published PyPI hash")
        receipt["coast_wheel_sha256"]=WHEEL_SHA
        coastdir=work/"COAST"
        coastdir.mkdir()
        with zipfile.ZipFile(wheel) as z:
            for n in ("gshhs_f.dat","gshhsmeta_f.dat"):
                members=[i for i in z.namelist() if i.endswith("/"+n)]
                abc.require(len(members)==1,"Missing or ambiguous coast file")
                (coastdir/n).write_bytes(z.read(members[0]))
        coastal=abc.coast(coastdir)
        (results/"coast_receipt.json").write_text(json.dumps(coastal,indent=2,allow_nan=False))
        abc.require(coastal["gate_pass"],"Full-resolution coastline gate failed")
        for op in ("Terrain-Correction","Terrain-Flattening"):
            log=results/(op+".txt")
            capture([a.snap,op,"-h"],log,check=False)
            abc.require(all(n in log.read_text(errors="replace") for n in abc.PARAMETERS),
                        "Installed SNAP operator lacks required parameter: "+op)
        for scenario in ("A","B","C"):
            for mode in ("RD","RTC"):
                name=scenario+"_"+mode
                graph=results/(name+".xml")
                graph.write_bytes(abc.graph((a.templates/("dual_"+mode+".xml")).read_bytes(),mode,scenario))
        scene=safe_unpack(a.archive,work)
        for scenario in ("A","B","C"):
            for mode in ("RD","RTC"):
                name=scenario+"_"+mode
                dest=results/(name+".tif")
                cmd=[a.snap,results/(name+".xml"),"-Pinput="+str(scene),"-Poutput="+str(dest)]
                if scenario!="A":
                    cmd.append("-Pdem="+str(work/f"DEM_{scenario}_classic.tif"))
                cmd.extend(["-q","2","-c","1024M","-e"])
                row=dict(scenario=scenario,mode=mode,status="STARTED")
                receipt["runs"].append(row)
                capture(cmd,results/(name+".log"))
                with rasterio.open(dest) as d:
                    abc.require(d.count==5 and d.crs.to_epsg()==32631,"Unexpected SNAP product")
                    row.update(shape=list(d.shape),transform=list(d.transform),crs=str(d.crs))
                row.update(status="OUTPUT_READABLE",sha256=abc.sha(dest))
        receipt["all_six_outputs_readable"]=True
        # Science and datum certification require independent comparison.
    except Exception as exc:
        receipt["error"]=type(exc).__name__+": "+str(exc)
        raise
    finally:
        (results/"run_receipt.json").write_text(json.dumps(receipt,indent=2,allow_nan=False))
        files=sorted(x for x in results.iterdir() if x.is_file())
        (results/"SHA256SUMS").write_text("".join(f"{abc.sha(x)}  {x.name}\n" for x in files))
        print("Receipts and logs:",results,flush=True)

if __name__=="__main__":
    main()
