from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_regional_paired_replay import paired_samples, summary
from alp_radiation_preserve import ARTIFACTS, archive_path


class PairedRegional(unittest.TestCase):
    def test_missing_is_not_a_warm_vote(self):
        c, ds = paired_samples([(None, -5), (-3, None), (None, None), (-2, -1), (-4, -3)])
        self.assertEqual((c["arome_only"], c["icon_only"], c["neither"], c["both"]), (1, 1, 1, 2))
        self.assertEqual(c["disagree_minus2"], 1)
        self.assertEqual(c["disagree_minus4"], 1)
        self.assertEqual(summary(c, ds)["tw_absolute_difference_mean_c"], 1)

    def test_empty_and_nonfinite(self):
        c, d = paired_samples([(float("nan"), None)])
        self.assertEqual(c["neither"], 1)
        self.assertIsNone(summary(c, d)["tw_absolute_difference_mean_c"])

    def test_pins_are_immutable(self):
        for artifact, run, size, digest in (
            (17232229862, 50309732112, 42586, "151cd8b214ea43cb047f315517594a8c527162187bd5a87b358f37663338d79f"),
            (17238805970, 50323395023, 63274, "6ac77bf833a03c27b0abec2804e33f0cfcc8c33dbd1dc30aa44b54f394a84777"),
        ):
            self.assertEqual(ARTIFACTS[artifact], (run, size, digest))
            self.assertEqual(archive_path(artifact, run, digest), f"alp/runs/regional-profiles/{run}/{artifact}-{digest}.zip")
