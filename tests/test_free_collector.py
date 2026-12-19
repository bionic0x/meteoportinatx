import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import nowcast
import pirineo


class FreeCollectorTests(unittest.TestCase):
    def test_exact_tile(self):
        pixels = [(0, 0, 0), (127, 255, 255), (128, 0, 0), (135, 90, 45), (255, 255, 255)]
        tile = pirineo._compact_tile(pixels)
        self.assertEqual(list(tile), [pirineo.terrarium_elev(*p) for p in pixels])
        self.assertEqual(tile.itemsize, 8)

    def test_unflagged_unchanged(self):
        with patch.dict(os.environ, {"NOWCAST_FREE_CHILD": "0"}):
            self.assertIsNone(nowcast._collector_limit())

    @unittest.skipUnless(sys.platform == "linux", "Linux child only")
    def test_child_budget_and_lower_inherited_limit(self):
        code = """
import nowcast
r = nowcast._collector_limit()
soft, hard = r.getrlimit(r.RLIMIT_AS)
assert 0 < soft <= 352 * 1024**2
r.setrlimit(r.RLIMIT_AS, (soft-1, hard))
nowcast._collector_limit()
assert r.getrlimit(r.RLIMIT_AS) == (soft-1, hard)
"""
        subprocess.run([sys.executable, "-c", code], cwd=SRC, check=True,
                       env={**os.environ, "NOWCAST_FREE_CHILD": "1"}, timeout=30)

    def test_decoded_pixels_bounded_and_unchanged(self):
        import portinatx_degen as pd
        def decode(blob):
            return len(blob), 1, [(v, 0, 0, 255) for v in blob]
        with patch.object(pd, "_PNG_MEMO", {}), patch.object(pd, "_PNG_CACHE_PIXELS", 4), \
                patch.object(pd, "_png_decode", side_effect=decode):
            for blob in (b"ab", b"cd", b"ef", b"12345", b"ab"):
                self.assertEqual(pd.png_decode(blob), decode(blob))
                self.assertLessEqual(sum(len(x[2]) for x in pd._PNG_MEMO.values()), 4)
