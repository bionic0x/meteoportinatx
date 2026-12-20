"""Adapter and alpha contract regression."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from geo_obs_h10_h11_adapter import self_test as adapter_test  # noqa: E402
from geo_obs_mask_archive_audit import self_test as mask_test  # noqa: E402
from geo_obs_alpha_gate import self_test as alpha_test  # noqa: E402


class AdapterAndAlphaTests(unittest.TestCase):
    def test_adapter(self):
        adapter_test()

    def test_masks(self):
        mask_test()

    def test_alpha(self):
        alpha_test()
