"""Local native ATL24.003 photon candidate extraction; no datum conversion."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import h5py
import numpy as np

BEAMS = tuple(f"gt{i}{side}" for i in range(1, 4) for side in "lr")
FIELDS = ("lat_ph", "lon_ph", "class_ph", "confidence", "delta_time",
          "index_ph", "ortho_h", "surface_h", "sigma_thu", "sigma_tvu")
BOX = (1.42, 39.06, 1.64, 39.22)
MAX_BYTES = 256 * 1024 * 1024
MAX_PER_BEAM = 10_000_000
MAX_LOCAL = 200_000
CHUNK = 100_000
NAME = re.compile(r"ATL24_\d{14}_\d{8}_\d{3}_\d{2}_003_\d{2}\.h5")


def sha_file(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def hard_member(group, name, kind):
    if not isinstance(group.get(name, getlink=True), h5py.HardLink):
        raise ValueError("missing or nonlocal HDF5 member")
    obj = group[name]
    if not isinstance(obj, kind):
        raise ValueError("unexpected HDF5 member type")
    return obj


def values(ds, start, end):
    a = ds[start:end].astype(np.float64)
    good = np.isfinite(a)
    for k in ("_FillValue", "missing_value"):
        if k in ds.attrs:
            for v in np.asarray(ds.attrs[k]).reshape(-1):
                good &= a != v
    return a, good


def decode(path):
    records, summaries = [], []
    w, s, e, n = BOX
    with h5py.File(path, "r") as f:
        for beam in BEAMS:
            if beam not in f:
                summaries.append({"beam": beam, "state": "ABSENT_NOT_ZERO"})
                continue
            g = hard_member(f, beam, h5py.Group)
            ds = {k: hard_member(g, k, h5py.Dataset) for k in FIELDS}
            shape = ds["lat_ph"].shape
            if (len(shape) != 1 or shape[0] > MAX_PER_BEAM
                    or any(v.shape != shape or v.dtype.kind not in "iuf"
                           or v.is_virtual or v.external for v in ds.values())):
                raise ValueError("unapproved photon array geometry/storage")
            count = local = bottom = rejected = kept = 0
            for lo in range(0, shape[0], CHUNK):
                hi = min(shape[0], lo+CHUNK)
                pairs = {k: values(v, lo, hi) for k, v in ds.items()}
                v = {k: x[0] for k, x in pairs.items()}
                good = {k: x[1] for k, x in pairs.items()}
                inside = (good["lat_ph"] & good["lon_ph"] &
                          (v["lon_ph"] >= w) & (v["lon_ph"] <= e) &
                          (v["lat_ph"] >= s) & (v["lat_ph"] <= n))
                bath = inside & good["class_ph"] & (v["class_ph"] == 40)
                quality = bath.copy()
                for k in FIELDS:
                    quality &= good[k]
                quality &= ((v["confidence"] >= 0) & (v["confidence"] <= 1) &
                            (v["sigma_thu"] >= 0) & (v["sigma_tvu"] >= 0) &
                            (v["sigma_thu"] <= 10000) & (v["sigma_tvu"] <= 10000) &
                            (np.abs(v["ortho_h"]) <= 12000) &
                            (np.abs(v["surface_h"]) <= 12000) &
                            (v["surface_h"] > v["ortho_h"]) &
                            (v["delta_time"] >= 0) &
                            (v["index_ph"] >= 0) & (v["index_ph"] < 2**53) &
                            (np.floor(v["index_ph"]) == v["index_ph"]))
                count += hi-lo
                local += int(inside.sum())
                bottom += int(bath.sum())
                kept += int(quality.sum())
                rejected += int((bath & ~quality).sum())
                if len(records)+int(quality.sum()) > MAX_LOCAL:
                    raise ValueError("local photon count exceeds bounded output")
                for i in np.flatnonzero(quality):
                    records.append({"beam": beam, "native_row": lo+int(i),
                                    **{k: float(v[k][i]) for k in FIELDS},
                                    "instantaneous_depth_candidate_m":
                                        float(v["surface_h"][i]-v["ortho_h"][i])})
            summaries.append({"beam": beam, "state": "DECODED_CANDIDATES_ONLY",
                              "native_rows": count, "local_rows": local,
                              "bottom_class_rows": bottom, "rejected": rejected, "kept": kept})
    if not any(r["state"] == "DECODED_CANDIDATES_ONLY" for r in summaries):
        raise ValueError("no native beam decoded")
    return summaries, records


def run(path, expected_sha, out):
    path, out = Path(path).resolve(), Path(out).resolve()
    root = Path(__file__).resolve().parents[1]
    if any(p == root or root in p.parents for p in (path, out)):
        raise ValueError("private inputs and outputs must be outside repository")
    if (not NAME.fullmatch(path.name) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha)
            or not 0 < path.stat().st_size <= MAX_BYTES or sha_file(path) != expected_sha):
        raise ValueError("native filename, size or owner supplied checksum mismatch")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"native_filename": path.name, "sha256_local": expected_sha,
              "provider_sha256_verified": False, "collection_attested_by_filename_only": True,
              "source_datum": "EGM08 orthometric (documented ATL24.003)",
              "horizontal_frame": "ITRF2014 documented; approximate lon/lat filter",
              "bbox": BOX, "lat_datum_conversion": False, "time_conversion": False,
              "ledger_eligible": False, "operational": False, "state": "UNKNOWN"}
    try:
        beams, rows = decode(path)
        # Recheck source identity after decoding; no claim of provider checksum.
        if sha_file(path) != expected_sha:
            raise ValueError("source changed")
        raw = json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()
        (out/"photons.json").write_bytes(raw)
        report.update(beams=beams, candidate_count=len(rows),
                      photons_sha256=hashlib.sha256(raw).hexdigest(),
                      state="PHOTON_CANDIDATES_ONLY" if rows else "NO_ACCEPTED_CANDIDATES_IN_DECODED_BEAMS")
    except Exception as exc:
        report["error_type"] = type(exc).__name__
    report["receipt_sha256"] = hashlib.sha256(json.dumps(report, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    (out/"receipt.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--sha256", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = run(args.input, args.sha256, args.out)
    print(json.dumps({k:result.get(k) for k in ("state","candidate_count","receipt_sha256","error_type")}))
    raise SystemExit(2 if result["state"] == "UNKNOWN" else 0)
