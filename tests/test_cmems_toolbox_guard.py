"""Offline security-version and conservative acquisition-size regressions."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cmems_toolbox_guard as guard  # noqa: E402
import geo_obs_marine_phy_wav_probe as phy  # noqa: E402
import geo_obs_cmems_sst_probe as sst  # noqa: E402


class GuardTests(unittest.TestCase):
    def test_exact_package_and_security_dependency(self):
        for toolbox, semver, ok in (("2.5.3", "3.2.2", True), ("2.4.1", "3.2.2", False),
                                    ("2.5.3", "3.1.0", False), ("2.5.4", "3.2.2", False),
                                    ("2.5.3", "3.2.0", True), ("2.5.3", "3.10.0", True),
                                    ("2.5.3", "3.2.0rc1", False), ("2.5.3", "4.0.0-rc.1", False),
                                    ("2.5.3", "03.2.0", False), ("2.5.3", "unknown", False)):
            with patch.object(guard, "version", side_effect=[toolbox, semver]):
                if ok:
                    self.assertEqual(guard.require_toolbox(), {"toolbox": toolbox, "semver": semver})
                else:
                    with self.assertRaises(ValueError):
                        guard.require_toolbox()

    def test_smaller_sst_cap_and_remaining_budget(self):
        good = {"status": "001", "variables": ["analysed_sst"], "file_size": 0.1,
                "data_transfer_size": 2.0}
        self.assertEqual(phy.dry_gate(SimpleNamespace(**good), ["analysed_sst"],
                                     max_file=sst.MAX_FILE,max_transfer=sst.MAX_ESTIMATED_MB),
                         {"estimated_file_mb": 0.1, "estimated_transfer_mb": 2.0})
        for change in ({"file_size": 3.0}, {"data_transfer_size": 17.0},
                       {"file_size": True}, {"status": "000"}, {"variables": ["other"]}):
            with self.assertRaises(ValueError):
                phy.dry_gate(SimpleNamespace(**{**good, **change}), ["analysed_sst"],
                             max_file=sst.MAX_FILE,max_transfer=sst.MAX_ESTIMATED_MB)
        with self.assertRaises(ValueError):
            phy.dry_gate(SimpleNamespace(**good), ["analysed_sst"],max_transfer=1.0)

    def test_sst_missing_auth_before_client_import(self):
        with patch.dict("os.environ", {}, clear=True), patch.object(sst, "require_toolbox") as check:
            result = sst.run(Path("/private/not-created"))
        check.assert_not_called()
        self.assertEqual(result["gate"], "MISSING_MARINE_CREDENTIALS")


if __name__ == "__main__":
    unittest.main()
