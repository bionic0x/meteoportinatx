import json
import os
import unittest
from importlib.util import find_spec
from pathlib import Path

# Full suite is mandatory in the dedicated SAT workflow.
if os.environ.get("SAT_STRICT") != "1" and any(
    find_spec(dep) is None for dep in ("jsonschema", "netCDF4", "eumdac")
):
    raise unittest.SkipTest("Optional satellite dependencies tested by SAT-01 CI")

import jsonschema

from scripts.sat01_li import summarize, distance


class TestLI(unittest.TestCase):
    def report(self, blocks, now=4000, errors=0):
        out = summarize({"MTI1": blocks}, now, errors)
        jsonschema.validate(out, json.loads(Path("schemas/sat01.json").read_text()))
        return out

    def test_empty(self):
        out = self.report([])
        self.assertEqual(out["state"], "UNAVAILABLE")
        self.assertIsNone(out["counts"]["portinatx"]["5"])

    def test_calm(self):
        blocks = [[a, a+600, []] for a in (2200, 2800, 3400)]
        out = self.report(blocks)
        self.assertEqual(out["state"], "FRESH")
        self.assertEqual(out["counts"]["pirineo"]["30"]["250"], 0)
        self.assertEqual(self.report(blocks, 4700)["state"], "DELAYED")
        self.assertEqual(self.report(blocks, 9500)["state"], "UNAVAILABLE")

    def test_gap(self):
        out = self.report([[2200, 2790, []], [2800, 3400, []], [3400, 4000, []]])
        self.assertEqual(out["state"], "PARTIAL")
        self.assertIsNone(out["counts"]["pirineo"]["30"])
        self.assertIsNotNone(out["counts"]["pirineo"]["15"])

    def test_duplicate_and_boundary(self):
        rows = [[1, t, 39.11, 1.52] for t in (3699, 3700, 3700, 4000)]
        rows.append([2, 3800, 39.31, 1.52])
        out = self.report([[2800, 3400, []], [3400, 4000, rows]], 4200)
        p = out["counts"]["portinatx"]
        self.assertEqual(list(p["5"].values()), [1, 2, 2, 2, 2])
        self.assertEqual(p["15"]["10"], 2)
        self.assertEqual(out["counts"]["pirineo"]["5"]["250"], 0)

    def test_error(self):
        self.assertIsNone(self.report([[3400, 4000, []]], errors=1)["counts"]["portinatx"]["5"])

    def test_distance(self):
        self.assertAlmostEqual(distance(0, 0, 1, 0), 111.195, places=2)

    def test_netcdf(self):
        try:
            from netCDF4 import Dataset
        except ImportError:
            self.skipTest("netCDF4 required in Actions")
        from scripts.sat01_li import decode
        with Dataset("sample", "w", diskless=True) as ds:
            ds.time_coverage_start = "2026-12-20T00:00:00Z"
            ds.time_coverage_end = "2026-12-20T00:00:10Z"
            ds.createDimension("flashes", 1)
            for name, value in dict(flash_id=8, flash_time=1500, latitude=39.11, longitude=1.52).items():
                ds.createVariable(name, "f8", ("flashes",))[:] = value
            ds.variables["flash_time"].units = "milliseconds since 2026-12-20 00:00:00"
            a, b, rows = decode(ds)
            self.assertEqual(rows[0][:2], [8, a+1.5])
            self.assertEqual(b-a, 10)

    def test_zip_cache_and_rejection(self):
        import io
        import os
        import zipfile
        from unittest.mock import patch, MagicMock
        from scripts.sat01_li import fetch
        from netCDF4 import Dataset
        import eumdac
        ds = Dataset("sample", "w", memory=16384)
        ds.time_coverage_start = "2026-12-20T00:00:00Z"
        ds.time_coverage_end = "2026-12-20T00:00:10Z"
        ds.createDimension("flashes", 1)
        for name, value in dict(flash_id=8, flash_time=1, latitude=39.11, longitude=1.52).items():
            ds.createVariable(name, "f8", ("flashes",))[:] = value
        ds.variables["flash_time"].units = "seconds since 2026-12-20 00:00:00"
        payload = bytes(ds.close())
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            archive.writestr("MTI1+LI-2-LFL-BODY.nc", payload)
        good, bad = MagicMock(), MagicMock()
        good.open.return_value = io.BytesIO(buf.getvalue())
        bad.open.return_value = io.BytesIO(b"broken")
        records = {}
        with patch.dict(os.environ, EUMDAC_USER="test", EUMDAC_PW="test"), patch.object(
                eumdac.token, "OAuth2Token"), patch.object(eumdac, "DataStore") as store:
            store.return_value.get_collection.return_value.search.return_value = [good, bad]
            self.assertEqual(fetch(1800000000, records), 1)
            self.assertEqual(records[str(good)][0][2][0][0], 8)
            self.assertNotIn(str(bad), records)
            fetch(1800000000, records)
            good.open.assert_called_once()

    def test_oauth(self):
        import os
        from unittest.mock import patch
        from eumdac.token import OAuth2Token
        from scripts.sat01_li import oauth_token
        with patch.dict(os.environ, EUMDAC_USER="fixture", EUMDAC_PW=""):
            with self.assertRaises(RuntimeError):
                oauth_token()
            os.environ["EUMDAC_PW"] = "fixture"
            self.assertIsInstance(oauth_token(), OAuth2Token)
