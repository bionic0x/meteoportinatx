"""Offline regression for the private marine pilot; no provider requests."""
import copy
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import geo_obs_marine_phy_wav_probe as m  # noqa: E402


def fixture():
    cats = {}
    plan = {"start": "2026-12-18T00:00:00Z", "streams": {}}
    for key, (product, dataset, variables) in m.STREAMS.items():
        p = cats.setdefault(product, {"products": [{"product_id": product, "datasets": []}]})
        p["products"][0]["datasets"].append({
            "dataset_id": dataset, "versions": [{"label": "202611", "parts": [{
                "name": "default", "services": [{"service_name": "arco-geo-series",
                                                 "variables": [{"short_name": v} for v in variables]}]}]}]})
        plan["streams"][key] = {
            "version": "202611", "part": "default", "terms_sha256": "a" * 64,
            "permission_reference": "synthetic-only", "private_acquisition_authorized": True}
    raw = {p: json.dumps(v).encode() for p, v in cats.items()}
    for key, (product, _, _) in m.STREAMS.items():
        plan["streams"][key]["catalogue_sha256"] = m.sha(raw[product])
    return plan, raw


class ContractTests(unittest.TestCase):
    def test_pinned_catalogue_and_permissions(self):
        plan, raw = fixture()
        self.assertEqual(m.read_plan(plan, raw).day, 18)
        for k, v in (("version", "latest"), ("private_acquisition_authorized", False),
                     ("catalogue_sha256", "0" * 64), ("part", "other")):
            broken = copy.deepcopy(plan)
            broken["streams"]["waves"][k] = v
            with self.assertRaises(ValueError):
                m.read_plan(broken, raw)

    def test_missing_auth_is_unknown(self):
        plan, raw = fixture()
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            result = m.run(plan, raw, Path(d))
        self.assertFalse(result["operational"])
        self.assertFalse(result["ledger_eligible"])
        self.assertFalse(result["restoration_verified"])
        for row in result["streams"].values():
            self.assertEqual(row["status"], "UNKNOWN")
            self.assertEqual(row["reason"], "MISSING_MARINE_CREDENTIALS")
            self.assertTrue(all(v is None for v in row["variables"].values()))

    def test_dry_gate(self):
        a = dict(status="001", variables=["zos"], file_size=0.1, data_transfer_size=2)
        self.assertEqual(m.dry_gate(SimpleNamespace(**a), ["zos"])["estimated_transfer_mb"], 2)
        for key, value in (("status", "000"), ("variables", ["uo"]), ("file_size", None),
                           ("data_transfer_size", float("nan")), ("data_transfer_size", 65)):
            with self.assertRaises(ValueError):
                m.dry_gate(SimpleNamespace(**{**a, key: value}), ["zos"])

    def test_per_variable_status(self):
        row = {"variables": {"uo": None, "vo": None}}
        m.record_diagnostic(row, {"status": "UNKNOWN", "fields": {
            "uo": {"series": [{"value": 0.0}]},
            "vo": {"series": [{"value": None}]}}})
        self.assertEqual(row["variables"], {"uo": "DIAGNOSTIC_READ", "vo": "UNKNOWN"})
        self.assertEqual(row["status"], "UNKNOWN")

    def test_no_local_path_in_repo(self):
        with self.assertRaises(ValueError):
            m.outside_repo(Path(__file__))


@unittest.skipUnless(all(importlib.util.find_spec(x) for x in ("numpy", "xarray")), "optional data libs")
class DataTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import xarray as xr
        self.np = np
        start = np.datetime64("2026-12-18T00:30")
        times = start + np.arange(72) * np.timedelta64(1, "h")
        self.start = dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc)
        self.ds = xr.Dataset(
            {"uo": (("time", "latitude", "longitude"), np.tile([[[0., 2., np.nan]]], (72, 1, 1)), {"units": "m/s"}),
             "vo": (("time", "latitude", "longitude"), np.tile([[[0., 4., np.nan]]], (72, 1, 1)), {"units": "m/s"})},
            coords={"time": times, "latitude": [39.1], "longitude": [1.50, 1.55, 1.60]})

    def test_fixed_joint_support_preserves_real_zero(self):
        self.ds["vo"].values[10, 0, 1] = self.np.nan
        r = m.inspect(self.ds, ["uo", "vo"], self.start)
        for v in ("uo", "vo"):
            f = r["fields"][v]
            self.assertEqual(f["fixed_cells"], 1)
            self.assertEqual(f["series"][0]["value"], 0)
            self.assertEqual(f["series"][0]["finite_eligible_cells"], 2)
            self.assertEqual(f["series"][10]["finite_eligible_cells"], 1)
        self.assertIsNone(r["forecast_initialization_utc"])

    def test_empty_is_unknown(self):
        self.ds["uo"].values[:] = self.np.nan
        r = m.inspect(self.ds, ["uo", "vo"], self.start)
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertIsNone(r["fields"]["vo"]["series"][0]["value"])

    def test_reject_bad_time_units_and_coordinates(self):
        with self.assertRaises(ValueError):
            m.inspect(self.ds.isel(time=slice(1, None)), ["uo", "vo"], self.start)
        with self.assertRaises(ValueError):
            m.inspect(self.ds.assign_coords(longitude=[1.50, 1.50, 1.60]), ["uo", "vo"], self.start)
        self.ds["uo"].attrs["units"] = "knots"
        with self.assertRaises(ValueError):
            m.inspect(self.ds, ["uo", "vo"], self.start)

    def test_circular_direction(self):
        self.ds["VMDR"] = (("time", "latitude", "longitude"),
                           self.np.tile([[[359., 1., self.np.nan]]], (72, 1, 1)), {"units": "degrees"})
        r = m.inspect(self.ds, ["VMDR"], self.start)
        angle = r["fields"]["VMDR"]["series"][0]["value"]
        self.assertLess(min(angle, 360-angle), 1e-8)
        self.ds["VMDR"].values[:, 0, :2] = [0, 180]
        self.assertIsNone(m.inspect(self.ds, ["VMDR"], self.start)["fields"]["VMDR"]["series"][0]["value"])


if __name__ == "__main__":
    unittest.main()
