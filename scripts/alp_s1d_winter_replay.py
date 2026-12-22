"""Owner-local, pinned S1D winter RD/RTC replay; no new scene acquisition."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

SOURCE = "6cca85a139bec789e9fbad0847abb646f69ff8ce3fe659b4851a287e0b8a546e"
SAFE = "S1D_IW_GRDH_1SDV_20261205T174625_20261205T174650_005773_00B1B1_D457.SAFE"
SIZE = 1759767636
GRAPHS = {
    "RD": "72b2bce209638e19877766fc0289f26965c2fc4bd99047f88726c47405859f1d",
    "RTC": "871af92bfa15a21fe807095e6083c9256bb8e9b4bf55c93fcd5a7caabe67bfb5",
}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def graph(path, mode):
    require(sha(path) == GRAPHS[mode], "reference graph hash mismatch")
    root = ET.parse(path).getroot()
    nodes = {n.findtext("operator"): n for n in root.findall("node")}
    require(nodes["Apply-Orbit-File"].findtext("parameters/continueOnFail") == "false",
            "orbit failure cannot be ignored")
    require(nodes["Apply-Orbit-File"].findtext("parameters/orbitType") == "Sentinel Precise (Auto Download)",
            "precise orbit required")
    require(all(nodes[k].findtext("parameters/selectedPolarisations") == "VV,VH"
                for k in ("ThermalNoiseRemoval", "Calibration")), "dual polarization required")
    tc = nodes["Terrain-Correction"]
    require(all(tc.findtext("parameters/"+k) == "true" for k in
                ("saveDEM", "saveLocalIncidenceAngle", "saveLayoverShadowMask", "alignToStandardGrid")),
            "terrain output gate")
    return path


def unpack(archive, work):
    require(archive.stat().st_size == SIZE and sha(archive) == SOURCE, "frozen archive identity")
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        require(len(infos) <= 100 and sum(i.file_size for i in infos) <= 8*1024**3,
                "ZIP extraction budget")
        names = [i.filename for i in infos]
        require(len(names) == len(set(names)), "duplicate ZIP members")
        for i in infos:
            p = PurePosixPath(i.filename)
            require(not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename
                    and not stat.S_ISLNK(i.external_attr >> 16) and p.parts[0] == SAFE,
                    "unsafe ZIP member")
        manifest = SAFE+"/manifest.safe"
        require(manifest in names, "manifest identity")
        for pol in ("vv", "vh"):
            require(any("/measurement/" in n and "-"+pol+"-" in n.lower()
                        and n.lower().endswith((".tif", ".tiff")) for n in names),
                    "missing polarization")
        z.extractall(work)
    return work/manifest


def inspect(path, mode, mask_path):
    import numpy as np
    import rasterio
    import tifffile

    with tifffile.TiffFile(path) as t:
        root = ET.fromstring(t.pages[0].tags[65000].value)
    records = [(int(x.findtext("BAND_INDEX")), x.findtext("BAND_NAME"))
               for x in root.findall(".//Spectral_Band_Info")]
    names = [n for _, n in sorted(records)]
    prefix = "Sigma0" if mode == "RD" else "Gamma0"
    expected = {prefix+"_VV", prefix+"_VH", "elevation", "localIncidenceAngle", "layoverShadowMask"}
    require(len(names) == 5 and set(names) == expected
            and sorted(i for i, _ in records) == list(range(5)), "unexpected named bands")
    with rasterio.open(path) as d:
        require(d.count == 5 and d.crs and d.crs.to_epsg() == 32631
                and d.transform.a == 20 and d.transform.e == -20
                and d.transform.b == d.transform.d == 0, "unexpected grid")
        profile = dict(driver="GTiff", width=d.width, height=d.height, count=1,
                       dtype="uint8", transform=d.transform, crs=d.crs, compress="deflate")
        valid_count = 0
        mask_values = {}
        with rasterio.open(mask_path, "w", **profile) as dest:
            for _, window in d.block_windows(1):
                a = d.read(window=window)
                b = dict(zip(names, a))
                m = b["layoverShadowMask"]
                continuous = [i+1 for i, n in enumerate(names) if n != "layoverShadowMask"]
                # Zero is the clear-mask code, not missing solely because a global nodata tag is zero.
                valid = (np.isfinite(a).all(axis=0) & (d.read_masks(continuous, window=window)>0).all(axis=0)
                         & (b[prefix+"_VV"]>0) & (b[prefix+"_VH"]>0)
                         & (b["localIncidenceAngle"]>0) & (b["localIncidenceAngle"]<90) & (m==0))
                valid_count += int(valid.sum())
                vals, counts = np.unique(m[np.isfinite(m)], return_counts=True)
                for k, v in zip(vals, counts):
                    k = str(float(k))
                    mask_values[k] = mask_values.get(k, 0) + int(v)
                dest.write(valid.astype("uint8"), 1, window=window)
        require(valid_count>0, "no common VV/VH clear support")
        return {"bands": names, "shape": list(d.shape), "transform": list(d.transform),
                "crs": d.crs.to_string(), "valid_dual_cells": valid_count,
                "total_grid_cells": d.width*d.height, "raw_mask_histogram": mask_values,
                "sha256": sha(path), "valid_mask_sha256": sha(mask_path)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "templates", "snap", "out"):
        p.add_argument("--"+name, type=Path, required=True)
    p.add_argument("--execute", action="store_true")
    a = p.parse_args()
    require(a.snap.is_file(), "SNAP GPT missing")
    plans = {m: graph(a.templates/("ALP_REF_01_"+m+".xml"), m) for m in GRAPHS}
    require(a.archive.stat().st_size == SIZE and sha(a.archive) == SOURCE, "frozen archive identity")
    if not a.execute:
        print("PLAN_ONLY: pinned full dual-pol scene and exact reference graphs")
        return
    a.out.mkdir(parents=True, exist_ok=False)
    report = {"schema": "alp-s1d-winter-replay/1", "source_sha256": SOURCE, "runs": [],
              "dual_pol_verified": False, "full_aoi_coverage_verified": False,
              "orbit_file_identity_verified": False, "datum_verified": False,
              "snow_state_verified": False, "operational": False, "ledger_eligible": False}
    try:
        with tempfile.TemporaryDirectory(prefix="S1D_WINTER_") as tmp:
            scene = unpack(a.archive, Path(tmp))
            for mode, template in plans.items():
                target = a.out/("S1D_"+mode+".xml")
                shutil.copyfile(template, target)
                product = a.out/("S1D_"+mode+".tif")
                row = {"mode": mode, "status": "STARTED", "graph_sha256": sha(target)}
                report["runs"].append(row)
                with (a.out/("S1D_"+mode+".log")).open("xb") as log:
                    r = subprocess.run([str(a.snap), str(target), "-Pinput="+str(scene),
                                        "-Poutput="+str(product), "-q", "2", "-c", "2048M", "-e"],
                                       stdout=log, stderr=subprocess.STDOUT)
                row["returncode"] = r.returncode
                require(r.returncode == 0, "SNAP failed; inspect log; no orbit fallback")
                row.update(inspect(product, mode, a.out/("S1D_"+mode+"_valid.tif")),
                           status="OUTPUT_VERIFIED_DUAL_POL")
            x, y = report["runs"]
            require((x["shape"], x["transform"], x["crs"]) == (y["shape"], y["transform"], y["crs"]),
                    "RD/RTC grids differ")
            report["dual_pol_verified"] = True
    except Exception as exc:
        report["error_type"] = type(exc).__name__
        report["error"] = str(exc)
        raise
    finally:
        (a.out/"replay_receipt.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
        files = sorted(x for x in a.out.iterdir() if x.is_file())
        (a.out/"SHA256SUMS").write_text("".join(sha(x)+"  "+x.name+"\n" for x in files))
        print("Results:", a.out)


if __name__ == "__main__":
    main()
