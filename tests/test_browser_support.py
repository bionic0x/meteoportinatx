"""Browser discovery regressions: macOS must preserve the signed app bundle path."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser_support as bs  # noqa: E402


class BrowserDiscovery(unittest.TestCase):
    def test_macos_bundle_precedes_path_alias(self):
        app = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        with patch.object(bs.shutil, "which", side_effect=lambda name: {
            app: app, "google-chrome": "/tmp/bin/google-chrome",
        }.get(name)):
            self.assertEqual(bs.find_chrome("darwin"), app)

    def test_macos_resolves_path_alias_if_bundle_is_elsewhere(self):
        with patch.object(bs.shutil, "which", side_effect=lambda name:
                          "/tmp/bin/google-chrome" if name == "google-chrome" else None), \
                patch.object(bs.os.path, "realpath", return_value="/other/Chrome") as resolve:
            self.assertEqual(bs.find_chrome("darwin"), "/other/Chrome")
            resolve.assert_called_once_with("/tmp/bin/google-chrome")

    def test_linux_keeps_launcher(self):
        with patch.object(bs.shutil, "which", side_effect=lambda name:
                          "/usr/bin/chromium" if name == "chromium" else None):
            self.assertEqual(bs.find_chrome("linux"), "/usr/bin/chromium")

    def test_missing_browser(self):
        with patch.object(bs.shutil, "which", return_value=None):
            self.assertIsNone(bs.find_chrome("darwin"))
            self.assertIsNone(bs.find_chrome("linux"))
