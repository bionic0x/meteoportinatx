"""Exact result pins; not calibration or operational snow forecasts."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alp_radiation_preserve import ARTIFACTS, archive_path

class H10WitnessReceiptArchive(unittest.TestCase):
    def test_exact_pins(self):
        pins = {
            17317375351: (50506220517, 4017, "c240dc5dee8c882195781875d3319d0b1abd63e92f29fa256253bdeba2020b50"),
            17318967472: (50510839792, 27805, "d81eee2755e10270da8fb631fe2d31652fb7a65a6d9c05b0e3910dae406aa81a"),
            17319036687: (50511102022, 27140, "e2040bb9bf17d1b4bcbe74edc18f3824b10a1f49b094d98af298fc6c8dc90d00"),
        }
        for aid, pin in pins.items():
            with self.subTest(aid=aid):
                self.assertEqual(ARTIFACTS[aid], pin)
                self.assertEqual(archive_path(aid, pin[0], pin[2]),
                                 f"alp/runs/radiation/{pin[0]}/{aid}-{pin[2]}.zip")
