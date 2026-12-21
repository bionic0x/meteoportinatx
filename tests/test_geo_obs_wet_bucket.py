import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_h11_wet_bucket import self_test as wet_test  # noqa: E402
from geo_obs_gfs_sflux_ranges import self_test as range_test  # noqa: E402

class WetBucketTests(unittest.TestCase):
    def test_wet_bucket(self):
        wet_test()
    def test_exact_ranges(self):
        range_test()
