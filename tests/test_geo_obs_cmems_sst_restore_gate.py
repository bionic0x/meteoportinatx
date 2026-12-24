import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import geo_obs_cmems_sst_replay as original
import geo_obs_cmems_sst_restore_gate as gate

STACK = all(importlib.util.find_spec(m) for m in ("numpy", "xarray", "h5netcdf"))
if os.getenv("CMEMS_REQUIRE_STACK") and not STACK:
    raise RuntimeError("numpy, xarray and h5netcdf required here")
SST_ATTRS = {"time_coverage_start": "20261217T190000Z", "time_coverage_end": "20261218T070000Z",
             "start_time": "20261217T190000Z", "stop_time": "20261218T070000Z", "date_created": "20261218T115814Z"}
ANOM_ATTRS = {"start_date": "2026-12-17", "start_time": "21:00:00", "stop_date": "2026-12-18",
              "stop_time": "06:00:00", "date_created": "20261218T115921Z"}


class ReadOnlyStore:
    """Sin put: cualquier intento de escritura en el archivo falla."""

    def __init__(self, files):
        self.files = files

    def stat(self, rel):
        return {"size": len(self.files[rel])} if rel in self.files else None

    def get(self, rel):
        return self.files[rel]


def pin(blobs):
    assets, files = {}, {}
    for name, raw in blobs.items():
        digest = hashlib.sha256(raw).hexdigest()
        assets[name] = ("synthetic", digest, name, len(raw))
        files[f"synthetic/{digest}-{name}"] = raw
    return assets, files


class Contract(unittest.TestCase):
    def test_pins_match_public_status_receipts(self):
        self.assertEqual(set(gate.ASSETS), {"receipt.json", "sst.nc", "anomaly.nc", "native-sst.nc", "native-anomaly.nc"})
        self.assertEqual(sum(a[3] for a in gate.ASSETS.values()), 1717 + 53546 + 32152 + 9687131)
        self.assertTrue(all(len(a[1]) == 64 for a in gate.ASSETS.values()))

    def test_restore_missing_size_and_hash(self):
        assets, files = pin({"receipt.json": b"abc", "sst.nc": b"defg"})
        rel = next(k for k in files if k.endswith("sst.nc"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(gate, "ASSETS", assets):
            gate.restore(ReadOnlyStore(files), Path(tmp))
            self.assertEqual((Path(tmp) / "sst.nc").read_bytes(), b"defg")
            for bad, error in (({k: v for k, v in files.items() if k != rel}, FileNotFoundError),
                               ({**files, rel: b"defgh"}, ValueError), ({**files, rel: b"defX"}, ValueError)):
                with self.assertRaises(error):
                    gate.restore(ReadOnlyStore(bad), Path(tmp))
            # Un tamaño distinto se rechaza antes de descargar.
            store = ReadOnlyStore({**files, rel: b"defgh"})
            with patch.object(store, "get", wraps=store.get) as get, self.assertRaises(ValueError):
                gate.restore(store, Path(tmp))
            self.assertNotIn(rel, [c.args[0] for c in get.call_args_list])

    def test_temporal(self):
        self.assertTrue(gate.temporal(SST_ATTRS, "sst.nc")["coherent"])
        self.assertTrue(gate.temporal(ANOM_ATTRS, "anomaly.nc")["coherent"])
        self.assertFalse(gate.temporal({**ANOM_ATTRS, "date_created": "20261218T050000Z"}, "anomaly.nc")["coherent"])
        self.assertFalse(gate.temporal({**ANOM_ATTRS, "start_date": "2026-12-16"}, "anomaly.nc")["coherent"])
        with self.assertRaises(ValueError):
            gate.temporal({**SST_ATTRS, "stop_time": "20261218T080000Z"}, "sst.nc")
        november = {k: v.replace("202612", "202611") for k, v in SST_ATTRS.items()}
        self.assertEqual(gate.arco_temporal_state(november, "sst.nc"), "INCOHERENT")
        self.assertEqual(gate.arco_temporal_state({}, "sst.nc"), "UNKNOWN")

    def test_authorization(self):
        from cds_owner_import import ROOT
        good = {"GITHUB_REPOSITORY": "bionic0x/meteoportinatx", "GITHUB_REF": "refs/heads/release/0.8.0-dev",
                "GITHUB_EVENT_NAME": "push", "GDRIVE_FOLDER_ID": ROOT}
        gate.authorize(good)
        for key, value in (("GITHUB_REPOSITORY", "x/y"), ("GITHUB_REF", "refs/heads/main"),
                           ("GITHUB_EVENT_NAME", "pull_request"), ("GDRIVE_FOLDER_ID", "x")):
            with self.assertRaises(PermissionError):
                gate.authorize({**good, key: value})

    def test_unauthorized_run_leaves_unknown_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            env = {k: v for k, v in os.environ.items() if not k.startswith(("GDRIVE_", "GITHUB_"))}
            run = subprocess.run([sys.executable, str(SCRIPTS / "geo_obs_cmems_sst_restore_gate.py"), "--out", str(out)],
                                 env=env, capture_output=True, text=True)
            report = json.loads(out.read_bytes())
        self.assertEqual((run.returncode, run.stdout, run.stderr), (1, "UNKNOWN\n", ""))
        self.assertEqual((report["state"], report["error_type"]), ("UNKNOWN", "PermissionError"))
        self.assertFalse(report["current_sst"] or report["operational"] or report["ledger_eligible"])


@unittest.skipUnless(STACK, "numpy, xarray y h5netcdf")
class Replay(unittest.TestCase):
    """Cadena completa sobre ficheros HDF5 sintéticos con el esquema de los originales."""

    def build(self, root, change=None):
        import numpy as np
        import xarray as xr
        lat, lon = original.expected_axis("latitude"), original.expected_axis("longitude")
        dims, shape = ("time", "latitude", "longitude"), (1, len(lat), len(lon))
        coords = {"time": np.array([gate.DAY], dtype="datetime64[ns]"), "latitude": lat, "longitude": lon}
        mask = np.ones(shape)
        mask.reshape(-1)[2911:] = 2
        field = np.where(mask == 1, 288.4321, np.nan)
        sst = xr.Dataset({"analysed_sst": (dims, field, {"units": "kelvin"}),
                          "analysis_error": (dims, np.where(mask == 1, .37, np.nan), {"units": "kelvin"}),
                          "mask": (dims, mask, {"units": "1"})}, coords=coords,
                         attrs={k: v.replace("202612", "202611") for k, v in SST_ATTRS.items()})
        anom = xr.Dataset({"sst_anomaly": (dims, np.where(mask == 1, 1.2345, np.nan), {"units": "Celsius"})}, coords=coords)
        natives = {}
        for name, data, attrs in (("sst.nc", sst, SST_ATTRS), ("anomaly.nc", anom, ANOM_ATTRS)):
            data.to_netcdf(root / name, engine="h5netcdf")
            # El nativo cubre más área y usa lat/lon.
            native = data.pad(longitude=(1, 0), constant_values=1)
            native = native.assign_coords(longitude=[lon[0] - original.STEP, *lon])
            native = native.rename({"latitude": "lat", "longitude": "lon"})
            native.attrs = dict(attrs)
            native["lat"].attrs["units"], native["lon"].attrs["units"] = "degrees_north", "degrees_east"
            natives[name] = native
        if change:
            change(natives)
        for name, native in natives.items():
            native.to_netcdf(root / ("native-" + name), engine="h5netcdf")
        with xr.open_dataset(root / "sst.nc") as s, xr.open_dataset(root / "anomaly.nc") as a:
            diagnostic = original.inspect(s, a)
        receipt = {"schema": "geo-obs-cmems-sst-diagnostic/0.1", "dataset_version": gate.VERSION, "day": gate.DAY,
                   "bbox": gate.BOX, "source_catalogue_sha256": original.CATALOGUE_ZIP, "ledger_eligible": False,
                   "gate": "DIAGNOSTIC_READ", "diagnostic": diagnostic, "assets": [
                       {"dataset_id": d, "filename": n, "bytes": (root / n).stat().st_size,
                        "sha256_subset": original.sha((root / n).read_bytes()), "sha256_source": None}
                       for d, n in original.EXPECTED.items()]}
        receipt["sha256_receipt"] = original.sha(original.canonical(receipt))
        (root / "receipt.json").write_bytes(original.canonical(receipt))
        return pin({n: (root / n).read_bytes() for n in gate.ASSETS})

    def run_audit(self, change=None, counts=None):
        with tempfile.TemporaryDirectory() as src, tempfile.TemporaryDirectory() as dst:
            assets, files = self.build(Path(src), change)
            with patch.object(gate, "ASSETS", assets), patch.object(gate, "RECEIPT_SHA", assets["receipt.json"][1]), \
                    patch.object(gate, "COUNTS", counts or gate.COUNTS):
                return gate.audit(ReadOnlyStore(files), Path(dst), ["start"])

    def test_full_chain_publishes_no_temperatures(self):
        report = self.run_audit()
        self.assertEqual(report["state"], "HISTORICAL_REPLAY_AND_NATIVE_PARITY_VERIFIED")
        self.assertEqual(report["counts"], gate.COUNTS)
        self.assertEqual(report["streams"]["sst.nc"]["arco_global_temporal"], "INCOHERENT")
        self.assertEqual(report["streams"]["anomaly.nc"]["variables"]["sst_anomaly"]["common_finite"], 2911)
        text = original.canonical(report).decode()
        for private in ("288.43", "15.28", "1.234", "0.37", "mean", "synthetic/", "geo/runs"):
            self.assertNotIn(private, text)

    def test_one_changed_cell_holds(self):
        def value(natives):
            natives["sst.nc"]["analysed_sst"].values[0, 0, 1] += .01

        def flag(natives):
            natives["sst.nc"]["mask"].values[0, 0, 1] = 4

        def gap(natives):
            natives["anomaly.nc"]["sst_anomaly"].values[0, 0, 1] = float("nan")
        for change in (value, flag, gap):
            with self.subTest(change.__name__):
                self.assertEqual(self.run_audit(change)["state"], "NATIVE_PARITY_HOLD")

    def test_incoherent_native_time_holds(self):
        def late(natives):
            natives["anomaly.nc"].attrs["date_created"] = "20261218T050000Z"
        self.assertEqual(self.run_audit(late)["state"], "NATIVE_PARITY_HOLD")

    def test_schema_changes_stop(self):
        def units(natives):
            natives["sst.nc"]["analysed_sst"].attrs["units"] = "Celsius"

        def shifted(natives):
            old = natives["sst.nc"]
            natives["sst.nc"] = old.assign_coords(lat=("lat", old.lat.values + .001, old.lat.attrs))

        def ambiguous(natives):
            old = natives["sst.nc"]
            natives["sst.nc"] = old.assign_coords(latitude=("lat", old.lat.values))

        def day(natives):
            old = natives["sst.nc"]
            natives["sst.nc"] = old.assign_coords(time=old.time.values + 86400 * 10**9)
        for change, reason in ((units, "variable identity"), (shifted, "native coordinate mismatch"),
                               (ambiguous, "ambiguous native"), (day, "daily time axis")):
            with self.subTest(change.__name__), self.assertRaisesRegex(ValueError, reason):
                self.run_audit(change)

    def test_counts_are_pinned(self):
        with self.assertRaises(ValueError):
            self.run_audit(counts={**gate.COUNTS, "sst_valid_cells": 2910})


if __name__ == "__main__":
    unittest.main()
