import importlib.util
import json
import os
import random
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import nasa_lst_cause as n  # noqa: E402

DOC = json.loads(n.MANIFEST.read_bytes())
WORKFLOW = n.trial.pilot.ROOT/".github/workflows/nasa-lst-cause.yml"


def scene(seed, forest=0., altitude=0., flag=0.):
    """Pasada simulada con efectos conocidos. El bosque abunda abajo y los dudosos arriba, como en la realidad."""
    rng, out = random.Random(seed), []
    for band in range(4):
        for sunny in (True, False):
            for cover in ("TREELESS", "FOREST"):
                for kind in ("CLEAN", "NEAR"):
                    count = 14+(20*(3-band) if cover == "FOREST" else 20*band)+(8*band if kind == "NEAR" else 0)
                    base = 1+forest*(cover == "FOREST")+altitude*(band < 2)+flag*(kind == "NEAR")+rng.gauss(0, .2)
                    out += [(band, sunny, cover, kind, rng.gauss(base, 1)) for _ in range(count)]
    return out


class CauseTests(unittest.TestCase):
    def readings(self, **kw):
        out = n.analyse({f"d{i}": scene(i, **kw) for i in range(8)})
        return {k: v["reading"] for k, v in out["contrasts"].items()}

    def test_each_cause_is_told_apart_from_the_others(self):
        small = {"FOREST": "SMALL", "ALTITUDE": "SMALL", "FLAG": "SMALL"}
        self.assertEqual(self.readings(), small)
        self.assertEqual(self.readings(forest=3.), small | {"FOREST": "RELEVANT"})
        self.assertEqual(self.readings(altitude=3.), small | {"ALTITUDE": "RELEVANT"})
        self.assertEqual(self.readings(flag=3.), small | {"FLAG": "RELEVANT"})
        self.assertEqual(self.readings(forest=-3.), small | {"FOREST": "OPPOSITE"})
        self.assertEqual(self.readings(forest=3., altitude=3.), small | {"FOREST": "RELEVANT", "ALTITUDE": "RELEVANT"})

    def test_little_support_or_wide_interval_is_undetermined(self):
        self.assertEqual(n.reading([3.]*5)["reading"], "UNDETERMINED")
        self.assertEqual(n.reading([6., -4.]*4)["reading"], "UNDETERMINED")
        few = [(2, True, c, "NEAR", 1.) for c in ("FOREST", "TREELESS") for _ in range(9)]
        self.assertEqual((n.cells(few, "FOREST"), n.cells(few, "ALTITUDE"), n.cells([(1, *x[1:]) for x in few*2], "FOREST")), ({}, {}, {}))

    def test_only_cells_present_in_six_passes_are_averaged(self):
        def one(gap, extra=None):
            rows = [(2, True, c, "NEAR", gap*(c == "FOREST")) for c in ("FOREST", "TREELESS") for _ in range(10)]
            return rows+[(3, True, c, "NEAR", (extra or 0)*(c == "FOREST")) for c in ("FOREST", "TREELESS") for _ in range(10 if extra else 0)]
        out = n.contrast({f"d{i}": one(2., 50. if i < 5 else None) for i in range(8)}, "FOREST")
        self.assertEqual((out["used_cells"], out["mean_c"], out["reading"]), (["2200 sur NEAR"], 2., "RELEVANT"))
        self.assertEqual(out["cells"]["d0"], {"2200 sur NEAR": (2., 10, 10), "2300 sur NEAR": (50., 10, 10)})

    def test_passes_are_chosen_with_ground_measurements_only(self):
        stations = [{"id": i, "kt": .85, "spread": .01} for i in n.trial.HIGH]
        altitude = {"Z3": 2229, "Z9": 2145, "ZC": 2413, "LOW": 500}
        ground = {(i, v): x for i in n.trial.HIGH for v, x in (("32", 4.), ("38", 300.))} | {("LOW", "32"): 20.}
        self.assertTrue(n.eligible(stations, ground, altitude))
        self.assertFalse(n.eligible(stations[:2], ground, altitude))
        self.assertFalse(n.eligible(stations, ground | {("Z3", "32"): 3.9, ("Z9", "32"): 3.9}, altitude))
        self.assertFalse(n.eligible(stations, ground | {("Z3", "38"): 299.}, altitude))

    def test_manifest_is_frozen_and_uses_archived_passes(self):
        doc = n.load()
        self.assertEqual(len(doc["passes"]), 8)
        known = {g["sha256"]: n.review.original_path(g) for g in json.loads(n.review.MANIFEST.read_bytes())["granules"]}
        names = {g["granules"]["VNP21"]["name"] for g in n.trial.load()["selection"]["dates"]}
        for g in doc["passes"]:
            if g["sha256"] in known:
                self.assertEqual(g["path"], known[g["sha256"]])
            else:
                self.assertIn(n.trial.SELECTION_SHA256, g["path"])
                self.assertIn(g["path"].rsplit("/", 1)[-1], names)
        with mock.patch.dict(n.PROTOCOL, min_pixels=1), self.assertRaises(ValueError):
            n.load()

    def test_only_the_trusted_context_without_nasa_credential(self):
        with mock.patch.object(sys, "argv", ["x"]), mock.patch.dict(os.environ, {}, clear=True), self.assertRaises(PermissionError):
            n.main()
        text = WORKFLOW.read_text(encoding="utf-8")
        offline, run = text.split("  cause:\n")
        self.assertNotIn("EARTHDATA", text)
        self.assertNotIn("secrets.", offline)
        self.assertIn("github.event_name == 'push'", run)
        for use in re.findall(r"uses: (\S+)", text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")
        for line in text.splitlines():
            self.assertFalse(re.match(r"\s*- run: [^|].*: ", line), line)

    @unittest.skipIf(any(importlib.util.find_spec(x) is None for x in ("numpy", "h5py")), "numpy y h5py en su workflow")
    def test_pixels_take_the_terrain_under_them(self):
        import numpy as np
        rows, cols = n.terrain.shape()
        z, south, tree = np.full((rows, cols), 2250.), np.full((rows, cols), .2), np.zeros((rows, cols))
        z[:100], tree[:, 270:], south[200:] = 1500., 60., -.2
        layers = [z, south, tree]
        at = [(50, 100), (150, 100), (150, 400), (250, 100), (150, 270)]
        lat = np.array([[n.terrain.NORTH-(r+.5)*n.terrain.DLAT for r, _ in at]+[45.]])
        lon = np.array([[n.terrain.WEST+(c+.5)*n.terrain.DLON for _, c in at]+[1.5]])
        granule = {"latitude": lat, "longitude": lon, "LST": np.full((1, 6), 13700, "u2"),
                   "QC": np.array([[0, 0, 0b100001, 0, 0, 0]], "u2")}
        out = n.extract(granule, [n.smooth(x) for x in layers])
        # El primero está demasiado bajo; el quinto cae en el límite del bosque (dos tercios de 60 %) y el sexto, fuera.
        self.assertEqual([x[:4] for x in out], [(2, True, "TREELESS", "CLEAN"), (2, True, "FOREST", "NEAR"), (2, False, "TREELESS", "CLEAN"),
                                                (2, True, "FOREST", "CLEAN")])
        self.assertAlmostEqual(out[0][4], .85)
        doc = {"terrain_sha256": n.grid_sha(layers), "passes": [{"overpass_utc": "2015-04-09T12:15:00", "path": "a/x.nc", "sha256": n.public.sha(b"x")}]}
        self.assertEqual(n.run(doc, lambda path: b"x", layers, lambda path: granule)["groups"]["TREELESS 2200-2400 CLEAN"]["n"], 2)
        with self.assertRaisesRegex(ValueError, "original differs"):
            n.run(doc, lambda path: b"y", layers, lambda path: granule)
        with self.assertRaisesRegex(ValueError, "terrain differs"):
            n.run({**doc, "terrain_sha256": "0"}, None, layers)


if __name__ == "__main__":
    unittest.main()
