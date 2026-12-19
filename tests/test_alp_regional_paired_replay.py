from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_regional_paired_replay import paired_samples, summary, BANDS, window_state, window_counts, summarize_windows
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


    def test_four_samples_and_threshold_equality(self):
        self.assertEqual(window_state([-4, -4, -4, -4], -4), "cold")
        self.assertEqual(window_state([-4, -4, -3, -4], -4), "not_cold")
        self.assertEqual(window_state([-4, -4, -4], -4), "unknown")
        self.assertEqual(window_state([-3, None, -5, -4], -4), "unknown")

    def test_gaps_and_overlap_preserved(self):
        from datetime import datetime, timedelta, timezone
        start = datetime(2026, 12, 18, tzinfo=timezone.utc)
        times = [start + timedelta(hours=i) for i in (0, 1, 2, 4, 5, 6, 7, 8)]
        icon = [[-4] * len(BANDS) for _ in times]
        arome = [[-3] * len(BANDS) for _ in times]
        out = summarize_windows(window_counts(times, icon, arome))["-4"]
        self.assertEqual(out["expected_starts"], 6 * len(BANDS))
        self.assertEqual(out["both_evaluable"], 2 * len(BANDS))
        self.assertEqual(out["neither_evaluable"], 4 * len(BANDS))
        self.assertEqual(out["disagreement"], 2 * len(BANDS))
        self.assertEqual(out["both_cold"], 0)

    def test_incomplete_model_not_classified_as_warm(self):
        from datetime import datetime, timedelta, timezone
        times = [datetime(2026, 12, 18, tzinfo=timezone.utc) + timedelta(hours=i) for i in range(4)]
        icon = [[None] * len(BANDS) for _ in times]
        arome = [[-4] * len(BANDS) for _ in times]
        x = summarize_windows(window_counts(times, icon, arome))["-4"]
        self.assertEqual(x["arome_only_evaluable"], len(BANDS))
        self.assertEqual(x["states_icon_arome"]["unknown/cold"], len(BANDS))
        self.assertEqual(x["disagreement"], 0)
