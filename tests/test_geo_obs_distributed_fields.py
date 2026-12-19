"""Distributed physics and mask intersection regression."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_distributed_fields import self_test as fields_test  # noqa: E402
from geo_obs_mask_intersections import self_test as mask_test  # noqa: E402

class DistributedFieldsTests(unittest.TestCase):
    def test_physical_columns(self):
        fields_test()

    def test_mask_intersections(self):
        mask_test()
