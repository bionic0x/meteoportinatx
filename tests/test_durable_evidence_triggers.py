"""Only exact workflow changes on trusted main can start offline-source replays."""
from pathlib import Path
import unittest


class DurableEvidenceTriggers(unittest.TestCase):
    def test_scoped_triggers_and_private_restore(self):
        for name in ("geo05-grandvalira-radiative-interval", "alp-regional-gfs-replay", "alp-regional-paired-replay"):
            path = f".github/workflows/{name}.yml"
            text = (Path(__file__).resolve().parents[1] / path).read_text()
            contract, replay = text.split("\n  replay:", 1)
            self.assertIn(f"  push:\n    branches: [main]\n    paths:\n      - '{path}'\npermissions:", contract)
            self.assertNotIn("  schedule:", text)
            self.assertNotIn("secrets.", contract)
            self.assertNotIn("actions/artifacts/", text)
            self.assertIn("github.repository == 'bionic0x/meteoportinatx'", replay)
            self.assertIn("github.ref == 'refs/heads/main'", replay)
            self.assertIn("(github.event_name == 'workflow_dispatch' || github.event_name == 'push')", replay)
            self.assertIn("vars.GDRIVE_ARCHIVE == 'activo'", replay)
            self.assertIn("alp_radiation_preserve.py --restore", replay)
