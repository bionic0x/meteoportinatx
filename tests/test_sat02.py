import os
import unittest
from importlib.util import find_spec
from datetime import datetime, timezone

# Full suite is mandatory in the dedicated SAT workflow.
if os.environ.get("SAT_STRICT") != "1" and any(
    find_spec(dep) is None for dep in ("numpy", "satpy", "pyresample", "xarray", "eumdac", "h5netcdf")
):
    raise unittest.SkipTest("Optional satellite dependencies tested by SAT-02 CI")

import numpy as np
from pyresample import AreaDefinition
from satpy import Scene
from xarray import DataArray

from scripts.sat02_fci import BOXES, cadence, entries, extract, select, stats


def area(i, n):
    h = 11136000/n
    return AreaDefinition("fci", "fci", "fci",
                          dict(proj="geos", h=35785831, lon_0=0, ellps="WGS84"),
                          5568, round(h/2000), (-5568000, -5568000+i*h, 5568000, -5568000+(i+1)*h))


class TestFCI(unittest.TestCase):
    def test_select(self):
        for n in (32, 40, 41, 48):
            hits = select(list(range(n)), lambda i: area(i, n))
            self.assertTrue(1 <= len(hits) < 8)
            self.assertEqual(hits, list(range(min(hits), max(hits)+1)))
        with self.assertRaises(ValueError):
            select([0], lambda i: area(0, 40))

    def test_scene(self):
        scene = Scene()
        grid = AreaDefinition("f", "f", "f", dict(proj="geos", h=35785831, lon_0=0,
                              ellps="WGS84"), 600, 600, (-600000, 3200000, 600000, 4400000))
        for name, value in (("ir_105", 220), ("wv_63", 223)):
            scene[name] = DataArray(np.full((600, 600), value), dims=["y", "x"],
                                    attrs=dict(area=grid, units="K"))
        for box in BOXES.values():
            out = extract(scene, box)
            self.assertEqual(out["max_btd_k"], 3)
            self.assertIsNone(out["cooling_k_10min"])

    def test_entries(self):
        names = ["MTI1+FCI-1C-RRAD-FDHSI-X-BODY--DIS-NC4E_C_EUMT_0001_%04d.nc" % i
                 for i in [3, 10]]
        self.assertEqual(entries(names[::-1]+["TRAIL.nc"]), names)
        with self.assertRaises(ValueError):
            entries(names*2)

    def test_mask(self):
        self.assertEqual(stats([np.nan, 222], [210, 221])["valid_fraction"], .5)
        with self.assertRaises(ValueError):
            stats([np.nan], [222])

    def test_cadence(self):
        li = dict(state="FRESH", through=datetime.fromtimestamp(4000, timezone.utc).isoformat(),
                  counts={k: {"30": {"250": 0}} for k in BOXES})
        self.assertEqual(cadence(4010, li, False, None), 30)
        self.assertEqual(cadence(4010, li, True, None), 10)
        self.assertEqual(cadence(4010, li, False, 3900), 10)
        self.assertEqual(cadence(4700, li, False, None), 10)
        self.assertEqual(cadence(4010, None, False, None), 10)
        li["counts"]["pirineo"]["30"]["250"] = 1
        self.assertEqual(cadence(4010, li, False, None), 10)

    def test_oauth(self):
        import os
        from unittest.mock import patch
        from eumdac.token import OAuth2Token
        from scripts.sat02_fci import oauth_token
        with patch.dict(os.environ, EUMDAC_USER="fixture", EUMDAC_PW=""):
            with self.assertRaises(RuntimeError):
                oauth_token()
            os.environ["EUMDAC_PW"] = "fixture"
            self.assertIsInstance(oauth_token(), OAuth2Token)

    def test_scalar_calibration(self):
        import io
        from types import SimpleNamespace
        import h5netcdf
        from scripts.sat02_fci import cache_scalars
        with h5netcdf.File(io.BytesIO(), "w") as ds:
            scalar = ds.create_variable("coefficient", (), float)
            scalar[()] = 2.5
            ds.dimensions["x"] = 2
            vector = ds.create_variable("grid", ("x",), float)
            handler = SimpleNamespace(file_content={"k": scalar, "x": vector},
                                      cached_file_content={})
            cache_scalars(handler)
            self.assertEqual(handler.cached_file_content["k"].item(), 2.5)
            self.assertNotIn("x", handler.cached_file_content)
