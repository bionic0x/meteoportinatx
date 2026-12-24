#!/usr/bin/env python3
"""Relectura independiente, solo lectura, de la SST diaria L4 del 18-12-2026 ya archivada en Drive.

No pide nada al proveedor ni usa la clave marina. Diagnóstico histórico de un día: no es SST actual.
Publica huellas, recuentos, unidades, cobertura y estados; nunca temperaturas ni rutas.
"""
import argparse
import datetime as dt
import hashlib
import os
from pathlib import Path
import tempfile

from geo_obs_cmems_sst_probe import ANOM, BOX, DAY, SST, VERSION
from geo_obs_cmems_sst_replay import canonical, replay, sha

ARCO = "geo/runs/cmems-sst-e1b-20261218"
NATIVE = "geo/runs/cmems-native-lineage-20261218"
STEM = "20261218000000-GOS-L4_GHRSST-SSTfnd-OISST_UHR_NRT"
RECEIPT_SHA = "7a12697e8bca1a9fd57a643b705aef555dcb134fa007847e174d291c984dc344"
# Fichero local -> (carpeta, SHA-256, sufijo, bytes). Contrastado con los artefactos de SOURCES (#501).
ASSETS = {
    "receipt.json": (ARCO, RECEIPT_SHA, "receipt.json", 1717),
    "sst.nc": (ARCO, "bbb034211d390cce51c0770f3ac65b2d069bd367f711832f717b2ad3186ba238", "sst.nc", 53546),
    "anomaly.nc": (ARCO, "ddaf8ae39cb3b14feadecb17a7b2c9ae6386a1b7480fcea5f68e9e75ff5df20c", "anomaly.nc", 32152),
    "native-sst.nc": (NATIVE, "c6457489611561bfec905b0d9bd3dfca3df95456a0fffac4fbf79c55b629c34a",
                      STEM + "-MED-v02.0-fv03.0.nc", 5489502),
    "native-anomaly.nc": (NATIVE, "1f30616393d4689d5230cd2ea4c700c6f88052699d7be0bae2cb633b2b6e7903",
                          STEM + "_ANOM-MED-v02.0-fv03.0.nc", 4197629),
}
SOURCES = {
    "17370339559": "d0d2f2f0c861071a48233738b633f51f5e137c9d9fef8acb6003c080b141c357",
    "17371939204": "07763953e051d42d8f2683cc906fe787b8b6d7cc61a8a97b4d7f6c9121851d23",
}
# Recuentos del recibo privado, publicados en #501.
COUNTS = {"grid_cells": 3564, "sea_mask_cells": 2911, "sst_valid_cells": 2911, "sst_anomaly_joint_valid_cells": 2911}
FIELDS = {"sst.nc": (SST, ("analysed_sst", "analysis_error", "mask")), "anomaly.nc": (ANOM, ("sst_anomaly",))}
FLAGS = {"schema": "geo-obs-cmems-sst-restore/1", "historical_single_day": True, "current_sst": False,
         "provider_requests_performed": 0, "marine_credentials_used": False, "archive_mutated": False,
         "physical_validation": False, "ledger_eligible": False, "operational": False,
         "public_redistribution": False, "provider_publication_time": "UNKNOWN",
         "local_uncertainty": "UNKNOWN"}


def restore(store, root):
    """Bytes exactos por ruta fijada; una ausencia o una diferencia detiene la relectura."""
    for name, (folder, digest, suffix, size) in ASSETS.items():
        rel = f"{folder}/{digest}-{suffix}"
        meta = store.stat(rel)
        if meta is None:
            raise FileNotFoundError("pinned asset missing")
        if meta["size"] != size:
            raise ValueError("pinned asset size mismatch")
        raw = store.get(rel)
        if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("pinned asset hash mismatch")
        (root / name).write_bytes(raw)


def timestamp(value):
    return dt.datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)


def temporal(attrs, name):
    """Portado de geo_obs_61_cmems_native_lineage.py (rama geo-obs-01-contract-probe, ea8c2665)."""
    if name == "sst.nc":
        start, end = timestamp(attrs["time_coverage_start"]), timestamp(attrs["time_coverage_end"])
        if (start, end) != (timestamp(attrs["start_time"]), timestamp(attrs["stop_time"])):
            raise ValueError("contradictory native coverage")
    else:
        start = dt.datetime.fromisoformat(attrs["start_date"] + "T" + attrs["start_time"] + "+00:00")
        end = dt.datetime.fromisoformat(attrs["stop_date"] + "T" + attrs["stop_time"] + "+00:00")
    nominal = dt.datetime.fromisoformat(DAY + "T00:00:00+00:00")
    coherent = start <= nominal <= end <= timestamp(attrs["date_created"]) and end - start <= dt.timedelta(days=1)
    return {"start": start.isoformat(), "end": end.isoformat(), "coherent": coherent}


def arco_temporal_state(attrs, name):
    """Los atributos globales ARCO pueden ser heredados: se declaran, no se corrigen ni bloquean."""
    try:
        return "COHERENT" if temporal(attrs, name)["coherent"] else "INCOHERENT"
    except (KeyError, TypeError, ValueError):
        return "UNKNOWN"


def compare(native, arco, name):
    """Paridad celda a celda en los centros nativos, sin interpolar. Portado del mismo script."""
    import numpy as np
    if {"lat", "lon"} <= set(native.coords) and not {"latitude", "longitude"} & set(native.variables):
        if native["lat"].dims != ("lat",) or native["lon"].dims != ("lon",):
            raise ValueError("unexpected native coordinate dimensions")
        if native["lat"].attrs.get("units") != "degrees_north" or native["lon"].attrs.get("units") != "degrees_east":
            raise ValueError("unexpected native coordinate units")
        native = native.rename({"lat": "latitude", "lon": "longitude"})
    elif not {"latitude", "longitude"} <= set(native.coords) or {"lat", "lon"} & set(native.variables):
        raise ValueError("ambiguous native coordinate schema")
    for data in (native, arco):
        if data.sizes["time"] != 1 or str(data.time.values[0])[:10] != DAY:
            raise ValueError("unexpected daily time axis")
    for axis in ("latitude", "longitude"):
        a = np.asarray(native[axis].values, dtype=float)
        b = np.asarray(arco[axis].values, dtype=float)
        if a.ndim != 1 or b.ndim != 1 or not np.isfinite(a).all() or len(np.unique(a)) != len(a):
            raise ValueError("native coordinate schema")
        idx = np.array([np.argmin(np.abs(a - x)) for x in b])
        if len(set(idx.tolist())) != len(b) or np.max(np.abs(a[idx] - b)) > 1e-5:
            raise ValueError("native coordinate mismatch")
        native = native.isel({axis: idx})
    dims = ("time", "latitude", "longitude")
    result = {}
    for v in FIELDS[name][1]:
        a, b = native[v], arco[v]
        units = [x.attrs.get("units", "").lower() for x in (a, b)]
        if set(a.dims) != set(dims) or set(b.dims) != set(dims) or units[0] != units[1]:
            raise ValueError("variable identity")
        x = a.transpose(*dims).values.astype(float)
        y = b.transpose(*dims).values.astype(float)
        valid = np.isfinite(x) & np.isfinite(y)
        unequal = int(np.count_nonzero(np.isfinite(x) != np.isfinite(y)))
        # Máscara exacta; campos por debajo del cuanto de empaquetado de 0,01 K.
        tol = 0 if v == "mask" else 1e-4
        different = int((np.abs(x[valid] - y[valid]) > tol).sum())
        result[v] = {"units": units[0] or "UNKNOWN", "cells": int(x.size), "common_finite": int(valid.sum()),
                     "validity_mismatch": unequal, "different_cells": different, "tolerance": tol,
                     "match": bool(valid.any() and unequal == 0 and different == 0)}
    return result


def audit(store, root, stage):
    import xarray as xr
    stage[:] = ["restore"]
    restore(store, root)
    stage[:] = ["replay"]
    # replay devuelve también medias de temperatura: solo salen de aquí los recuentos.
    done = replay(root, RECEIPT_SHA)
    counts = {k: done["diagnostic"][k] for k in COUNTS}
    if counts != COUNTS:
        raise ValueError("frozen counts mismatch")
    streams = {}
    for name, (dataset, _) in FIELDS.items():
        stage[:] = ["compare:" + name]
        with xr.open_dataset(root / ("native-" + name)) as native, xr.open_dataset(root / name) as arco:
            variables = compare(native, arco, name)
            stage[:] = ["temporal:" + name]
            when = temporal(native.attrs, name)
            streams[name] = {"dataset": dataset, "variables": variables, "native_coverage_utc": when,
                             "arco_global_temporal": arco_temporal_state(arco.attrs, name)}
    ok = all(s["native_coverage_utc"]["coherent"] and all(v["match"] for v in s["variables"].values())
             for s in streams.values())
    return {**FLAGS, "state": "HISTORICAL_REPLAY_AND_NATIVE_PARITY_VERIFIED" if ok else "NATIVE_PARITY_HOLD",
            "day": DAY, "dataset_version": VERSION, "bbox": list(BOX),
            "assets": [{"name": n, "sha256": a[1], "bytes": a[3]} for n, a in ASSETS.items()],
            "source_status_artifacts": SOURCES, "arco_replay": done["status"], "counts": counts, "streams": streams}


def authorize(env):
    from cds_owner_import import ROOT
    if (env.get("GITHUB_REPOSITORY") != "bionic0x/meteoportinatx"
            or env.get("GITHUB_REF") != "refs/heads/release/0.8.0-dev"
            or env.get("GITHUB_EVENT_NAME") != "push"
            or env.get("GDRIVE_FOLDER_ID") != ROOT):
        raise PermissionError("authorized private restore only")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    stage = ["authorize"]
    try:
        authorize(os.environ)
        from archive_store import GDriveStore
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "assets"
            root.mkdir()
            report = audit(GDriveStore(state_dir=Path(tmp) / "state"), root, stage)
    except Exception as exc:
        # Nunca el texto del error: puede contener rutas privadas.
        report = {**FLAGS, "state": "UNKNOWN", "stage": stage[0], "error_type": type(exc).__name__}
    report["sha256_receipt"] = sha(canonical(report))
    args.out.write_bytes(canonical(report))
    print(report["state"])
    return int(report["state"] != "HISTORICAL_REPLAY_AND_NATIVE_PARITY_VERIFIED")


if __name__ == "__main__":
    raise SystemExit(main())
